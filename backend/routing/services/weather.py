"""Weather: Open-Meteo hourly forecasts, per-checkpoint risk, departure scan and corridor heatmap."""
import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import requests
from django.conf import settings
from django.core.cache import cache

from ..geo import cumulative_miles, interpolate_at, simplify_polyline, slice_polyline
from .risk_engine import evaluate_checkpoint_risk, route_sort_key, summarize_route_risk

logger = logging.getLogger(__name__)

BATCH_SIZE = 100
MAX_WORKERS = 2
MAX_FORECAST_DAYS = 16
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall,temperature_2m,weather_code"
HEATMAP_HOURS = 48
SCAN_STEP_HOURS = 2
SCAN_SPAN_HOURS = 24
MET_NO_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
MET_NO_HEADERS = {"User-Agent": "RigWeather/1.0 (https://github.com/rigweather)"}

Coord = tuple[float, float]
Forecasts = dict[Coord, dict[str, Any]]


class WeatherError(Exception):
    def __init__(self, message: str, rate_limited: bool = False, retry_after: float = 0.0):
        super().__init__(message)
        self.rate_limited = rate_limited
        self.retry_after = retry_after


# --------------------------------------------------------------------------- #
# Fetching
# --------------------------------------------------------------------------- #
def snap(lat: float, lon: float) -> Coord:
    """Snap to a ~0.25 deg (~17 mi) grid to deduplicate checkpoints and avoid API rate limits."""
    return round(lat * 4.0) / 4.0, round(lon * 4.0) / 4.0


def forecast_days_for(end_dt: datetime, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    days = (end_dt.astimezone(timezone.utc).date() - now.date()).days + 1
    return max(2, min(MAX_FORECAST_DAYS, days))


def _fetch_chunk(chunk: list[Coord], days: int) -> list[dict[str, Any]]:
    params = {
        "latitude": ",".join(f"{lat:.2f}" for lat, _ in chunk),
        "longitude": ",".join(f"{lon:.2f}" for _, lon in chunk),
        "hourly": HOURLY_VARS,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "temperature_unit": "fahrenheit",
        "timezone": "UTC",
        "forecast_days": days,
    }
    last_error = "unknown error"
    for attempt in range(3):
        try:
            resp = requests.get(settings.ROUTING["OPEN_METEO_URL"], params=params, timeout=20)
        except requests.RequestException as exc:
            last_error = str(exc)
            delay = 1.0 * (attempt + 1)
        else:
            if resp.ok:
                payload = resp.json()
                data = [payload] if isinstance(payload, dict) else payload
                if len(data) != len(chunk):
                    raise WeatherError("Weather service returned an unexpected number of locations.")
                return data
            last_error = f"HTTP {resp.status_code}"
            if resp.status_code == 429:
                retry_raw = resp.headers.get("Retry-After")
                try:
                    retry_after = float(retry_raw) if retry_raw else 0.0
                except ValueError:
                    retry_after = 0.0
                if retry_after > 10.0:
                    raise WeatherError(
                        f"Weather service rate-limited ({last_error}).",
                        rate_limited=True,
                        retry_after=retry_after,
                    )
                delay = min(5.0, retry_after) if retry_after > 0 else 2.0 * (attempt + 1)
            elif resp.status_code >= 500:
                delay = 1.0 * (attempt + 1)
            else:
                break  # a client error will not fix itself
        time.sleep(delay)
    raise WeatherError(
        f"Weather service unavailable ({last_error}). Please try again shortly.",
        rate_limited=("429" in last_error),
    )


def _fetch_met_no_point(coord: Coord) -> dict[str, Any]:
    """Fetch forecast from MET Norway (keyless global fallback) and convert to Open-Meteo shape."""
    resp = requests.get(
        MET_NO_URL,
        params={"lat": f"{coord[0]:.2f}", "lon": f"{coord[1]:.2f}"},
        headers=MET_NO_HEADERS,
        timeout=15,
    )
    if not resp.ok:
        raise WeatherError(f"Fallback weather service returned HTTP {resp.status_code}.")
    payload = resp.json()
    series = payload.get("properties", {}).get("timeseries", [])
    times: list[str] = []
    winds: list[float] = []
    gusts: list[float] = []
    rains: list[float] = []
    snows: list[float] = []
    temps: list[float | None] = []
    codes: list[int] = []

    for entry in series:
        times.append(entry["time"].replace("Z", "+00:00")[:16])
        data = entry.get("data", {})
        inst = data.get("instant", {}).get("details", {})
        wind_ms = float(inst.get("wind_speed") or 0.0)
        gust_ms = float(inst.get("wind_speed_of_gust") or wind_ms)
        temp_c = inst.get("air_temperature")

        next_1h = data.get("next_1_hours") or {}
        next_6h = data.get("next_6_hours") or {}
        if next_1h:
            precip_mm = float(next_1h.get("details", {}).get("precipitation_amount") or 0.0)
            symbol = str(next_1h.get("summary", {}).get("symbol_code") or "")
        elif next_6h:
            precip_mm = float(next_6h.get("details", {}).get("precipitation_amount") or 0.0) / 6.0
            symbol = str(next_6h.get("summary", {}).get("symbol_code") or "")
        else:
            precip_mm = 0.0
            symbol = ""

        precip_in = precip_mm / 25.4
        is_snow = "snow" in symbol or (temp_c is not None and float(temp_c) <= 0.5 and "rain" not in symbol)
        if is_snow:
            rains.append(0.0)
            snows.append(round(precip_in * 10.0, 3))  # 10:1 snow-to-liquid ratio
        else:
            rains.append(round(precip_in, 3))
            snows.append(0.0)

        winds.append(round(wind_ms * 2.23694, 1))
        gusts.append(round(gust_ms * 2.23694, 1))
        temps.append(round(float(temp_c) * 9.0 / 5.0 + 32.0, 1) if temp_c is not None else None)
        codes.append(0)

    return {
        "hourly_units": {"snowfall": "inch"},
        "hourly": {
            "time": times,
            "wind_speed_10m": winds,
            "wind_gusts_10m": gusts,
            "rain": rains,
            "showers": [0.0] * len(times),
            "snowfall": snows,
            "temperature_2m": temps,
            "weather_code": codes,
        },
    }


def _fetch_met_no_batch(coords: list[Coord]) -> list[dict[str, Any]]:
    """Fetch fallback forecasts on a ~0.5 deg grid in parallel."""
    coarse_map: dict[Coord, Coord] = {
        c: (round(c[0] * 2.0) / 2.0, round(c[1] * 2.0) / 2.0) for c in coords
    }
    unique_coarse = list(dict.fromkeys(coarse_map.values()))
    with ThreadPoolExecutor(max_workers=min(6, len(unique_coarse))) as pool:
        coarse_results = list(pool.map(_fetch_met_no_point, unique_coarse))
    by_coarse = dict(zip(unique_coarse, coarse_results))
    return [by_coarse[coarse_map[c]] for c in coords]


def fetch_forecasts(coords: list[Coord], days: int) -> Forecasts:
    """Hourly forecasts for every distinct (snapped) coordinate: cached, batched, with MET Norway fallback."""
    unique = list(dict.fromkeys(snap(*c) for c in coords))
    ttl = settings.ROUTING["WEATHER_CACHE_SECONDS"]
    result: Forecasts = {}
    missing: list[Coord] = []
    for c in unique:
        hit = cache.get(f"wx:{days}:{c[0]}:{c[1]}")
        if hit is not None:
            result[c] = hit
        else:
            missing.append(c)

    if missing:
        use_fallback = bool(cache.get("open_meteo_rate_limited"))
        if not use_fallback:
            chunks = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
            try:
                fetched: list[list[dict[str, Any]]] = []
                for idx, ch in enumerate(chunks):
                    if idx > 0:
                        time.sleep(0.2)
                    fetched.append(_fetch_chunk(ch, days))
                for chunk, data in zip(chunks, fetched):
                    for c, forecast in zip(chunk, data):
                        result[c] = forecast
                        cache.set(f"wx:{days}:{c[0]}:{c[1]}", forecast, ttl)
                return result
            except WeatherError as exc:
                if not exc.rate_limited:
                    raise
                cooldown = int(min(600, max(60, exc.retry_after or 180)))
                cache.set("open_meteo_rate_limited", True, cooldown)
                logger.warning("Open-Meteo rate-limited (429); falling back to MET Norway for %ds", cooldown)

        fallback_data = _fetch_met_no_batch(missing)
        for c, forecast in zip(missing, fallback_data):
            result[c] = forecast
            cache.set(f"wx:{days}:{c[0]}:{c[1]}", forecast, min(ttl, 900))
    return result


# --------------------------------------------------------------------------- #
# Reading a forecast
# --------------------------------------------------------------------------- #
def _parse_utc_hour(time_str: str) -> datetime:
    dt = datetime.fromisoformat(time_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _val(arr: list[Any], idx: int) -> float:
    return float(arr[idx] or 0.0) if idx < len(arr) else 0.0


def raw_weather_at(forecast: dict[str, Any], target: datetime) -> tuple[dict[str, Any], bool]:
    """Un-rounded conditions at the hour nearest `target`.

    Returns (conditions, extrapolated). `extrapolated` is True when `target` falls outside
    the forecast window and the nearest available hour was used instead.
    """
    hourly = forecast.get("hourly", {})
    times: list[str] = hourly.get("time", [])
    if not times:
        raise WeatherError("Weather service returned an empty forecast.")

    first = _parse_utc_hour(times[0])
    raw_idx = int(round((target.astimezone(timezone.utc) - first).total_seconds() / 3600.0))
    idx = max(0, min(len(times) - 1, raw_idx))

    units = forecast.get("hourly_units", {})
    snow = _val(hourly.get("snowfall", []), idx)
    if (units.get("snowfall") or "").lower() == "cm":  # defensive: unit follows precipitation_unit
        snow /= 2.54

    temp_c_or_f = hourly.get("temperature_2m", [None] * len(times))[idx]
    temp_f = None
    if temp_c_or_f is not None:
        temp_f = float(temp_c_or_f) if (units.get("temperature_2m") or "").endswith("F") else float(temp_c_or_f) * 9 / 5 + 32

    return {
        "wind_mph": _val(hourly.get("wind_speed_10m", []), idx),
        "gust_mph": _val(hourly.get("wind_gusts_10m", []), idx),
        # liquid precipitation = stratiform rain + convective showers
        "rain_in_hr": _val(hourly.get("rain", []), idx) + _val(hourly.get("showers", []), idx),
        "snow_in_hr": snow,
        "temp_f": temp_f,
        "weather_code": int(_val(hourly.get("weather_code", []), idx)),
    }, idx != raw_idx


def _display(raw: dict[str, Any]) -> dict[str, Any]:
    """Rounded copy for the UI. Classification always uses the raw values."""
    return {
        "wind_mph": round(raw["wind_mph"], 1),
        "gust_mph": round(raw["gust_mph"], 1),
        "rain_in_hr": round(raw["rain_in_hr"], 3),
        "snow_in_hr": round(raw["snow_in_hr"], 3),
        "temp_f": round(raw["temp_f"], 1) if raw["temp_f"] is not None else None,
        "weather_code": raw["weather_code"],
    }


def _risk_dict(raw: dict[str, Any], load_weight_lbs: float) -> dict[str, Any]:
    r = evaluate_checkpoint_risk(
        wind_mph=raw["wind_mph"],
        rain_in_hr=raw["rain_in_hr"],
        snow_in_hr=raw["snow_in_hr"],
        load_weight_lbs=load_weight_lbs,
    )
    return {
        "overall_risk": r.overall_risk,
        "risk_score": r.risk_score,
        "wind_risk": r.wind_risk,
        "rain_risk": r.rain_risk,
        "snow_risk": r.snow_risk,
        "load_rule_applied": r.load_rule_applied,
    }


# --------------------------------------------------------------------------- #
# Route enrichment
# --------------------------------------------------------------------------- #
def required_end_time(routes: list[dict[str, Any]], departure_dt: datetime) -> datetime:
    """Latest moment weather is needed: slowest arrival plus the departure-scan window."""
    longest = max((r["duration_seconds"] for r in routes), default=0)
    return departure_dt + timedelta(seconds=longest, hours=SCAN_SPAN_HOURS + 1)


def enrich_routes_with_weather(
    routes: list[dict[str, Any]],
    load_weight_lbs: float,
    forecasts: Forecasts,
) -> bool:
    """Attach weather + risk to every checkpoint at its own ETA. Returns True if any
    checkpoint had to fall back to the edge of the forecast window."""
    extrapolated_any = False
    for route in routes:
        for cp in route["checkpoints"]:
            forecast = forecasts[snap(cp["lat"], cp["lon"])]
            raw, extrapolated = raw_weather_at(forecast, datetime.fromisoformat(cp["eta_iso"]))
            extrapolated_any |= extrapolated
            cp["weather"] = _display(raw)
            cp["risk"] = _risk_dict(raw, load_weight_lbs)
            cp["forecast_extrapolated"] = extrapolated
    return extrapolated_any


def build_risk_segments(route: dict[str, Any]) -> list[dict[str, Any]]:
    """Colourable polyline pieces: consecutive checkpoint segments of the same risk are merged."""
    full = route["geometry_full"]
    cum = cumulative_miles(full)
    cps = route["checkpoints"]
    if len(cps) < 2:
        return []

    bounds = [0.0]
    for a, b in zip(cps, cps[1:]):
        bounds.append((a["poly_mile"] + b["poly_mile"]) / 2.0)
    bounds.append(cum[-1])

    pieces: list[dict[str, Any]] = []
    for cp, start, end in zip(cps, bounds, bounds[1:]):
        level = cp["risk"]["overall_risk"]
        if pieces and pieces[-1]["risk"] == level:
            pieces[-1]["end"] = end
        else:
            pieces.append({"risk": level, "start": start, "end": end})

    segments = []
    for p in pieces:
        coords = slice_polyline(full, cum, p["start"], p["end"])
        if len(coords) >= 2:
            segments.append({"risk": p["risk"], "coords": simplify_polyline(coords)})
    return segments


def scan_departure_windows(
    routes: list[dict[str, Any]],
    forecasts: Forecasts,
    load_weight_lbs: float,
    departure_dt: datetime,
    now: datetime,
) -> list[dict[str, Any]]:
    """Re-run the recommendation for departures every 2 h over the next 24 h.

    The hourly forecast already covers those hours, so this costs no extra API calls:
    only the ETAs at each checkpoint shift.
    """
    options = []
    for offset in range(0, SCAN_SPAN_HOURS + 1, SCAN_STEP_HOURS):
        shifted = departure_dt + timedelta(hours=offset)
        scored = []
        for route in routes:
            cps = []
            for cp in route["checkpoints"]:
                eta = shifted + timedelta(seconds=cp["eta_offset_seconds"])
                raw, _ = raw_weather_at(forecasts[snap(cp["lat"], cp["lon"])], eta)
                cps.append({
                    "segment_miles": cp["segment_miles"],
                    "milepost": cp["milepost"],
                    "risk": _risk_dict(raw, load_weight_lbs),
                })
            scored.append({
                "id": route["id"],
                "duration_seconds": route["duration_seconds"],
                "summary": summarize_route_risk(cps, route["distance_miles"]),
            })
        best = min(scored, key=route_sort_key)
        s = best["summary"]
        options.append({
            "offset_hours": offset,
            "departure_iso": shifted.isoformat(),
            "best_route_id": best["id"],
            "no_travel_miles": s["no_travel_miles"],
            "severe_miles": s["severe_miles"],
            "high_miles": s["high_miles"],
            "avg_risk": s["avg_risk"],
            "max_risk": s["max_risk"],
        })
    return options


# --------------------------------------------------------------------------- #
# Corridor heatmap
# --------------------------------------------------------------------------- #
def corridor_points(routes: list[dict[str, Any]]) -> list[Coord]:
    """Evenly spaced points along every route (by distance, not vertex count), de-duplicated
    where routes overlap, so the heatmap covers the whole trip corridor."""
    cfg = settings.ROUTING
    max_points = cfg["HEATMAP_MAX_POINTS"]
    total_miles = sum(r["distance_miles"] for r in routes) or 1.0
    spacing = max(cfg["HEATMAP_SPACING_MILES"], total_miles / (max_points * 0.85))
    cell = spacing / 69.0 * 0.7  # de-dupe radius in degrees

    seen: set[tuple[int, int]] = set()
    points: list[Coord] = []
    for route in routes:
        coords = route.get("geometry_full") or route["geometry"]
        cum = cumulative_miles(coords)
        n = max(1, math.ceil(cum[-1] / spacing))
        hint = 0
        for k in range(n + 1):
            lat, lon, hint = interpolate_at(coords, cum, min(cum[-1], k * spacing), hint)
            key = (int(lat // cell), int(lon // cell))
            if key in seen:
                continue
            seen.add(key)
            points.append(snap(lat, lon))
    if len(points) > max_points:
        stride = len(points) / max_points
        points = [points[int(i * stride)] for i in range(max_points)]
    return list(dict.fromkeys(points))


def build_corridor_heatmap(
    points: list[Coord],
    forecasts: Forecasts,
    base_dt: datetime,
    load_weight_lbs: float,
) -> dict[str, Any]:
    """0-48 h dataset the browser can scrub through with zero further API calls.

    `frames[i][h] = [wind_mph, rain_in_hr, snow_in_hr, risk_score]` for point i at base+h hours.
    """
    base = base_dt.replace(minute=0, second=0, microsecond=0)
    out_points = []
    for pt in points:
        forecast = forecasts[pt]
        frames = []
        for h in range(HEATMAP_HOURS + 1):
            raw, _ = raw_weather_at(forecast, base + timedelta(hours=h))
            risk = evaluate_checkpoint_risk(
                wind_mph=raw["wind_mph"],
                rain_in_hr=raw["rain_in_hr"],
                snow_in_hr=raw["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            frames.append([round(raw["wind_mph"], 1), round(raw["rain_in_hr"], 3), round(raw["snow_in_hr"], 3), risk.risk_score])
        out_points.append({"lat": pt[0], "lon": pt[1], "frames": frames})
    return {"start_iso": base.isoformat(), "hour_count": HEATMAP_HOURS + 1, "points": out_points}
