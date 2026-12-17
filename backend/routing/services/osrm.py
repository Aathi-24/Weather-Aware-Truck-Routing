"""Routing: fetch 3 distinct driving routes and sample weather checkpoints along them."""
import math
from datetime import datetime, timedelta
from typing import Any

import requests
from django.conf import settings

from ..geo import (
    METERS_PER_MILE,
    cumulative_miles,
    haversine_miles,  # re-exported for backwards compatibility
    interpolate_at,
    simplify_polyline,
)

__all__ = [
    "RoutingError",
    "fetch_three_routes",
    "format_duration",
    "haversine_miles",
    "sample_route_checkpoints",
]


class RoutingError(Exception):
    pass


def format_duration(seconds: float) -> str:
    total_mins = int(round(seconds / 60))
    hours, mins = divmod(total_mins, 60)
    return f"{hours}h {mins}m" if hours > 0 else f"{mins}m"


def _route_via_label(osrm_route: dict[str, Any]) -> str:
    """The two roads on which the route spends the most distance, e.g. 'I-80 / I-76'."""
    road_distances: dict[str, float] = {}
    for leg in osrm_route.get("legs", []):
        for step in leg.get("steps", []):
            name = (step.get("ref") or step.get("name") or "").strip()
            if name and name != "unnamed road":
                road_distances[name] = road_distances.get(name, 0.0) + float(step.get("distance", 0.0))
    top = sorted(road_distances.items(), key=lambda kv: kv[1], reverse=True)[:2]
    return " / ".join(name for name, _ in top)


def _is_duplicate_route(candidate: dict[str, Any], existing: list[dict[str, Any]]) -> bool:
    for route in existing:
        dist_diff = abs(route["distance"] - candidate["distance"]) / max(route["distance"], 1.0)
        dur_diff = abs(route["duration"] - candidate["duration"]) / max(route["duration"], 1.0)
        if dist_diff < 0.012 and dur_diff < 0.012:
            return True
    return False


def _query_osrm(coords: list[tuple[float, float]], alternatives: int = 3) -> list[dict[str, Any]]:
    coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords)
    params = {
        "alternatives": str(alternatives) if len(coords) == 2 else "false",
        "overview": "full",
        "geometries": "geojson",
        "steps": "true",
    }
    url = f"{settings.ROUTING['OSRM_BASE_URL']}/{coord_str}"
    resp = requests.get(url, params=params, timeout=20)
    if resp.status_code == 400 or resp.status_code == 404:
        # OSRM answers 400 with a JSON body for NoRoute / NoSegment
        try:
            body = resp.json()
        except ValueError:
            body = {}
        raise RoutingError(_friendly_osrm_error(body))
    if not resp.ok:
        raise RoutingError(f"Routing service returned HTTP {resp.status_code}.")
    data = resp.json()
    if data.get("code") != "Ok":
        raise RoutingError(_friendly_osrm_error(data))
    return data.get("routes", [])


def _friendly_osrm_error(body: dict[str, Any]) -> str:
    code = body.get("code")
    if code == "NoRoute":
        return "No drivable route exists between these locations (are they on different continents?)."
    if code == "NoSegment":
        return "One of the locations is too far from a drivable road."
    return body.get("message") or "The routing service could not find a driving route."


def _synthesize_alternatives(origin: tuple[float, float], dest: tuple[float, float], unique: list[dict[str, Any]]) -> None:
    """Fill `unique` up to 3 routes using perpendicular via-points when OSRM offers too few."""
    o_lat, o_lon = origin
    d_lat, d_lon = dest
    mid_lat, mid_lon = (o_lat + d_lat) / 2.0, (o_lon + d_lon) / 2.0
    dlat, dlon = d_lat - o_lat, d_lon - o_lon
    chord = math.hypot(dlat, dlon) or 0.5
    perp_lat, perp_lon = -dlon / chord, dlat / chord
    max_detour = settings.ROUTING["MAX_ALTERNATIVE_DETOUR"]

    for factor in (0.12, -0.12, 0.2, -0.2, 0.3, -0.3):
        if len(unique) >= 3:
            return
        via = (mid_lat + perp_lat * chord * factor, mid_lon + perp_lon * chord * factor)
        try:
            alts = _query_osrm([origin, via, dest], alternatives=1)
        except (RoutingError, requests.RequestException):
            continue
        for r in alts:
            fastest = min(x["duration"] for x in unique) if unique else r["duration"]
            if r["duration"] > fastest * max_detour:
                continue  # absurd detour, not a realistic option for a driver
            if not _is_duplicate_route(r, unique):
                unique.append(r)
                break


def fetch_three_routes(origin: dict[str, Any], destination: dict[str, Any]) -> list[dict[str, Any]]:
    """Return up to 3 distinct routes. Each carries its full-resolution geometry under
    `geometry_full` (used for sampling) and a simplified `geometry` (sent to the browser)."""
    o = (origin["lat"], origin["lon"])
    d = (destination["lat"], destination["lon"])

    if haversine_miles(*o, *d) < 0.3:
        raise RoutingError("Origin and destination are the same place.")

    try:
        routes = _query_osrm([o, d], alternatives=3)
        unique: list[dict[str, Any]] = []
        for r in routes:
            if not _is_duplicate_route(r, unique):
                unique.append(r)
            if len(unique) == 3:
                break
        if len(unique) < 3:
            _synthesize_alternatives(o, d, unique)
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service unreachable: {exc}") from exc

    if not unique:
        raise RoutingError("No driving routes found between origin and destination.")

    factor = settings.ROUTING["TRUCK_DURATION_FACTOR"]
    formatted = []
    for idx, r in enumerate(unique[:3]):
        full = [[c[1], c[0]] for c in r["geometry"]["coordinates"]]
        duration = float(r["duration"]) * factor
        formatted.append({
            "id": f"route-{idx + 1}",
            "via": _route_via_label(r),
            "distance_miles": round(float(r["distance"]) / METERS_PER_MILE, 1),
            "duration_seconds": round(duration),
            "duration_text": format_duration(duration),
            "geometry_full": full,
            "geometry": simplify_polyline(full),
        })
    return formatted


def sample_route_checkpoints(route: dict[str, Any], interval_miles: int, departure_dt: datetime) -> list[dict[str, Any]]:
    """Sample checkpoints every `interval_miles` (10/25/50) along the route.

    Each checkpoint gets an ETA assuming constant average speed, and a `segment_miles`
    share of the route (midpoint-to-midpoint) so per-level mileage sums to the trip total.
    """
    coords: list[list[float]] = route.get("geometry_full") or route["geometry"]
    total_miles = float(route["distance_miles"])
    total_duration = float(route["duration_seconds"])
    if len(coords) < 2:
        return []

    cum = cumulative_miles(coords)
    polyline_miles = cum[-1] or max(total_miles, 0.1)

    targets = [0.0]
    d = float(interval_miles)
    while d < polyline_miles - 0.5:
        targets.append(d)
        d += float(interval_miles)
    targets.append(polyline_miles)

    points: list[dict[str, Any]] = []
    hint = 0
    for target in targets:
        lat, lon, hint = interpolate_at(coords, cum, target, hint)
        fraction = target / polyline_miles
        eta_offset = fraction * total_duration
        points.append({
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "milepost": round(fraction * total_miles, 1),
            "poly_mile": target,
            "eta_offset_seconds": round(eta_offset),
            "eta_iso": (departure_dt + timedelta(seconds=eta_offset)).isoformat(),
        })

    n = len(points)
    for i, pt in enumerate(points):
        if n == 1:
            seg = total_miles
        elif i == 0:
            seg = (points[1]["milepost"] - pt["milepost"]) / 2.0
        elif i == n - 1:
            seg = (pt["milepost"] - points[i - 1]["milepost"]) / 2.0
        else:
            seg = (points[i + 1]["milepost"] - points[i - 1]["milepost"]) / 2.0
        pt["index"] = i
        pt["segment_miles"] = round(max(0.0, seg), 2)
    return points
