<<<<<<< HEAD
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any
=======
"""Weather: Open-Meteo hourly forecasts, per-checkpoint risk, departure scan and corridor heatmap."""
import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
>>>>>>> 21c67e6bbb75d809c20a116576f10316f3108db5

import requests
from django.conf import settings
from django.core.cache import cache

from ..geo import cumulative_miles, interpolate_at, simplify_polyline, slice_polyline
from .risk_engine import evaluate_checkpoint_risk, route_sort_key, summarize_route_risk

logger = logging.getLogger(__name__)

BATCH_SIZE = 40
MAX_WORKERS = 4
MAX_FORECAST_DAYS = 16
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall,temperature_2m,weather_code"
HEATMAP_HOURS = 48
SCAN_STEP_HOURS = 2
SCAN_SPAN_HOURS = 24

Coord = tuple[float, float]
Forecasts = dict[Coord, dict[str, Any]]


class WeatherError(Exception):
    pass


# --------------------------------------------------------------------------- #
# Fetching
# --------------------------------------------------------------------------- #
def snap(lat: float, lon: float) -> Coord:
    """Forecast grid cells are ~11 km wide, so ~1 km snapping loses nothing and lets us dedupe/cache."""
    return round(lat, 2), round(lon, 2)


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
            resp = requests.get(settings.ROUTING["OPEN_METEO_URL"], params=params, timeout=25)
        except requests.RequestException as exc:
            last_error = str(exc)
        else:
            if resp.ok:
                payload = resp.json()
                data = [payload] if isinstance(payload, dict) else payload
                if len(data) != len(chunk):
                    raise WeatherError("Weather service returned an unexpected number of locations.")
                return data
            last_error = f"HTTP {resp.status_code}"
            if resp.status_code < 500 and resp.status_code != 429:
                break  # a client error will not fix itself
        time.sleep(0.6 * (attempt + 1))
    raise WeatherError(f"Weather service unavailable ({last_error}). Please try again shortly.")


def fetch_forecasts(coords: list[Coord], days: int) -> Forecasts:
    """Hourly forecasts for every distinct (snapped) coordinate: cached, batched and parallel."""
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
        chunks = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(chunks))) as pool:
            fetched = list(pool.map(lambda ch: _fetch_chunk(ch, days), chunks))
        for chunk, data in zip(chunks, fetched):
            for c, forecast in zip(chunk, data):
                result[c] = forecast
                cache.set(f"wx:{days}:{c[0]}:{c[1]}", forecast, ttl)
    return result


# --------------------------------------------------------------------------- #
# Reading a forecast
# --------------------------------------------------------------------------- #
def _parse_utc_hour(time_str: str) -> datetime:
    dt = datetime.fromisoformat(time_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


<<<<<<< HEAD
def _fetch_chunk(chunk: list[tuple[float, float]]) -> list[dict[str, Any]]:
    lats = ",".join(f"{lat:.4f}" for lat, _ in chunk)
    lons = ",".join(f"{lon:.4f}" for _, lon in chunk)
    params = {
        "latitude": lats,
        "longitude": lons,
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,snowfall,temperature_2m,weather_code",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "forecast_days": 10,
    }
    try:
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=20)
        if not resp.ok:
            raise WeatherError(f"Open-Meteo returned HTTP {resp.status_code}")
        payload = resp.json()
    except requests.RequestException as exc:
        raise WeatherError(f"Weather service unreachable: {exc}") from exc

    # Single coordinate returns a dict; multiple coordinates return a list of dicts
    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list):
        return payload
    raise WeatherError("Unexpected response format from Open-Meteo.")


def _fetch_open_meteo_batch(coords: list[tuple[float, float]]) -> list[dict[str, Any]]:
    if not coords:
        return []

    chunks = [coords[i : i + BATCH_SIZE] for i in range(0, len(coords), BATCH_SIZE)]
    if len(chunks) == 1:
        return _fetch_chunk(chunks[0])

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as executor:
        for chunk_res in executor.map(_fetch_chunk, chunks):
            results.extend(chunk_res)
    return results
=======
def _val(arr: list[Any], idx: int) -> float:
    return float(arr[idx] or 0.0) if idx < len(arr) else 0.0
>>>>>>> 21c67e6bbb75d809c20a116576f10316f3108db5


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
