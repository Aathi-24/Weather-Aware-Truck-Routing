from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from .osrm import haversine_miles
from .risk_engine import evaluate_checkpoint_risk


OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
BATCH_SIZE = 40


class WeatherError(Exception):
    pass


def _parse_utc_hour(time_str: str) -> datetime:
    # Open-Meteo returns e.g. "2026-12-15T14:00"
    dt = datetime.fromisoformat(time_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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


def _extract_hourly_entry(forecast_obj: dict[str, Any], target_dt_utc: datetime) -> dict[str, Any]:
    hourly = forecast_obj.get("hourly", {})
    units = forecast_obj.get("hourly_units", {})
    times: list[str] = hourly.get("time", [])

    if not times:
        return {
            "wind_mph": 0.0,
            "gust_mph": 0.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
            "temp_f": None,
            "weather_code": 0,
        }

    # Find closest hour index
    first_dt = _parse_utc_hour(times[0])
    diff_hours = int(round((target_dt_utc - first_dt).total_seconds() / 3600.0))
    idx = max(0, min(len(times) - 1, diff_hours))

    wind_arr = hourly.get("wind_speed_10m", [])
    gust_arr = hourly.get("wind_gusts_10m", [])
    rain_arr = hourly.get("rain", [])
    snow_arr = hourly.get("snowfall", [])
    temp_arr = hourly.get("temperature_2m", [])
    code_arr = hourly.get("weather_code", [])

    wind = float(wind_arr[idx] or 0.0) if idx < len(wind_arr) else 0.0
    gust = float(gust_arr[idx] or 0.0) if idx < len(gust_arr) else 0.0
    rain = float(rain_arr[idx] or 0.0) if idx < len(rain_arr) else 0.0
    snow_raw = float(snow_arr[idx] or 0.0) if idx < len(snow_arr) else 0.0
    # Open-Meteo returns snowfall in cm even when precipitation_unit=inch
    snow_unit = (units.get("snowfall") or "cm").lower()
    snow = snow_raw / 2.54 if snow_unit == "cm" else snow_raw

    temp_c = temp_arr[idx] if idx < len(temp_arr) else None
    temp_f = round(float(temp_c) * 9.0 / 5.0 + 32.0, 1) if temp_c is not None else None
    w_code = int(code_arr[idx] or 0) if idx < len(code_arr) else 0

    return {
        "wind_mph": round(wind, 1),
        "gust_mph": round(gust, 1),
        "rain_in_hr": round(rain, 3),
        "snow_in_hr": round(snow, 3),
        "temp_f": temp_f,
        "weather_code": w_code,
    }


def enrich_routes_with_weather(
    routes: list[dict[str, Any]],
    load_weight_lbs: float,
) -> None:
    """Fetch weather at each checkpoint's exact ETA and attach risk evaluations."""
    all_coords: list[tuple[float, float]] = []
    coord_refs: list[dict[str, Any]] = []

    for route in routes:
        for cp in route["checkpoints"]:
            all_coords.append((cp["lat"], cp["lon"]))
            coord_refs.append(cp)

    forecasts = _fetch_open_meteo_batch(all_coords)

    for cp, forecast in zip(coord_refs, forecasts):
        eta_dt = datetime.fromisoformat(cp["eta_iso"])
        if eta_dt.tzinfo is None:
            eta_dt = eta_dt.replace(tzinfo=timezone.utc)
        eta_utc = eta_dt.astimezone(timezone.utc)

        wx = _extract_hourly_entry(forecast, eta_utc)
        risk = evaluate_checkpoint_risk(
            wind_mph=wx["wind_mph"],
            rain_in_hr=wx["rain_in_hr"],
            snow_in_hr=wx["snow_in_hr"],
            load_weight_lbs=load_weight_lbs,
        )
        cp["weather"] = wx
        cp["risk"] = {
            "overall_risk": risk.overall_risk,
            "risk_score": risk.risk_score,
            "wind_risk": risk.wind_risk,
            "rain_risk": risk.rain_risk,
            "snow_risk": risk.snow_risk,
            "load_rule_applied": risk.load_rule_applied,
        }


def build_corridor_heatmap(
    routes: list[dict[str, Any]],
    base_dt_utc: datetime,
    load_weight_lbs: float,
) -> dict[str, Any]:
    """
    Build a 0-48 hour weather heatmap dataset along the trip corridor.
    Samples ~36-45 points along and around the 3 routes so the frontend slider
    can scrub hours 0..48 smoothly with no extra API calls.
    """
    # Collect representative points along each route + lateral corridor offsets
    candidate_pts: list[tuple[float, float]] = []
    for route in routes:
        geom = route["geometry"]
        if not geom:
            continue
        step = max(1, len(geom) // 10)
        for i in range(0, len(geom), step):
            lat, lon = geom[i]
            candidate_pts.append((lat, lon))
        candidate_pts.append((geom[-1][0], geom[-1][1]))

    # Deduplicate points within 18 miles of each other, cap at 36 points
    corridor_pts: list[tuple[float, float]] = []
    for lat, lon in candidate_pts:
        if all(haversine_miles(lat, lon, p_lat, p_lon) > 18.0 for p_lat, p_lon in corridor_pts):
            corridor_pts.append((round(lat, 4), round(lon, 4)))
        if len(corridor_pts) >= 36:
            break

    forecasts = _fetch_open_meteo_batch(corridor_pts)

    hours_meta = [
        {
            "hour": h,
            "timestamp_iso": (base_dt_utc + timedelta(hours=h)).isoformat(),
        }
        for h in range(49)
    ]

    points_data: list[dict[str, Any]] = []
    for (lat, lon), forecast in zip(corridor_pts, forecasts):
        hourly_frames = []
        for h in range(49):
            target_dt = base_dt_utc + timedelta(hours=h)
            wx = _extract_hourly_entry(forecast, target_dt)
            risk = evaluate_checkpoint_risk(
                wind_mph=wx["wind_mph"],
                rain_in_hr=wx["rain_in_hr"],
                snow_in_hr=wx["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            hourly_frames.append({
                "w": wx["wind_mph"],
                "r": wx["rain_in_hr"],
                "s": wx["snow_in_hr"],
                "k": risk.risk_score,
            })
        points_data.append({
            "lat": lat,
            "lon": lon,
            "hours": hourly_frames,
        })

    return {
        "hours": hours_meta,
        "points": points_data,
    }
