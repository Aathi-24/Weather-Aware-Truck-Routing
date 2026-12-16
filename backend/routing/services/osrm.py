import math
from datetime import datetime, timedelta
from typing import Any

import requests


EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344
OSRM_BASE = "https://router.project-osrm.org/route/v1/driving"


class RoutingError(Exception):
    pass


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points in statute miles."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def format_duration(seconds: float) -> str:
    total_mins = int(round(seconds / 60))
    hours, mins = divmod(total_mins, 60)
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _extract_route_label(osrm_route: dict[str, Any], index: int) -> str:
    """Pick the most prominent road/highway name from OSRM steps."""
    road_distances: dict[str, float] = {}
    for leg in osrm_route.get("legs", []):
        for step in leg.get("steps", []):
            name = (step.get("ref") or step.get("name") or "").strip()
            if name and name != "unnamed road":
                road_distances[name] = road_distances.get(name, 0.0) + float(step.get("distance", 0.0))

    if road_distances:
        top_roads = sorted(road_distances.items(), key=lambda kv: kv[1], reverse=True)[:2]
        label = " / ".join(r[0] for r in top_roads)
        return f"Route {index + 1} (via {label})"
    return f"Route {index + 1}"


def _is_duplicate_route(candidate: dict[str, Any], existing: list[dict[str, Any]]) -> bool:
    c_dist = candidate["distance"]
    c_dur = candidate["duration"]
    for route in existing:
        dist_diff = abs(route["distance"] - c_dist) / max(route["distance"], 1.0)
        dur_diff = abs(route["duration"] - c_dur) / max(route["duration"], 1.0)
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
    resp = requests.get(f"{OSRM_BASE}/{coord_str}", params=params, timeout=15)
    if not resp.ok:
        raise RoutingError(f"OSRM routing failed with HTTP {resp.status_code}")
    data = resp.json()
    if data.get("code") != "Ok":
        raise RoutingError(data.get("message") or "OSRM could not find a driving route.")
    return data.get("routes", [])


def fetch_three_routes(
    origin: dict[str, Any],
    destination: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fetch up to 3 distinct driving routes from OSRM, generating via-point alternatives if needed."""
    o_lat, o_lon = origin["lat"], origin["lon"]
    d_lat, d_lon = destination["lat"], destination["lon"]

    try:
        routes = _query_osrm([(o_lat, o_lon), (d_lat, d_lon)], alternatives=3)
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service unreachable: {exc}") from exc

    unique_routes: list[dict[str, Any]] = []
    for r in routes:
        if not _is_duplicate_route(r, unique_routes):
            unique_routes.append(r)
        if len(unique_routes) == 3:
            break

    # If OSRM returned < 3 routes, synthesize alternatives using perpendicular via-points
    if len(unique_routes) < 3:
        mid_lat = (o_lat + d_lat) / 2.0
        mid_lon = (o_lon + d_lon) / 2.0
        dlat = d_lat - o_lat
        dlon = d_lon - o_lon
        chord = math.hypot(dlat, dlon) or 0.5
        perp_lat = -dlon / chord
        perp_lon = dlat / chord

        for factor in (0.16, -0.16, 0.28, -0.28, 0.40, -0.40):
            if len(unique_routes) >= 3:
                break
            via_lat = mid_lat + perp_lat * chord * factor
            via_lon = mid_lon + perp_lon * chord * factor
            try:
                alt_routes = _query_osrm([(o_lat, o_lon), (via_lat, via_lon), (d_lat, d_lon)], alternatives=1)
                for r in alt_routes:
                    if not _is_duplicate_route(r, unique_routes):
                        unique_routes.append(r)
                        break
            except (RoutingError, requests.RequestException):
                continue

    if not unique_routes:
        raise RoutingError("No driving routes found between origin and destination.")

    formatted = []
    for idx, r in enumerate(unique_routes[:3]):
        coords_lonlat = r["geometry"]["coordinates"]
        coords_latlon = [[c[1], c[0]] for c in coords_lonlat]
        distance_miles = float(r["distance"]) / METERS_PER_MILE
        duration_seconds = float(r["duration"])
        formatted.append({
            "id": f"route-{idx + 1}",
            "name": _extract_route_label(r, idx),
            "distance_miles": round(distance_miles, 1),
            "duration_seconds": round(duration_seconds),
            "duration_text": format_duration(duration_seconds),
            "geometry": coords_latlon,
        })

    return formatted


def sample_route_checkpoints(
    route: dict[str, Any],
    interval_miles: int,
    departure_dt: datetime,
) -> list[dict[str, Any]]:
    """
    Sample checkpoints along a route every `interval_miles` (10, 25, or 50 miles),
    computing each checkpoint's ETA and midpoint-to-midpoint segment miles.
    """
    coords: list[list[float]] = route["geometry"]
    total_miles = float(route["distance_miles"])
    total_duration = float(route["duration_seconds"])

    if not coords or len(coords) < 2:
        return []

    # Build cumulative mileages along polyline vertices
    cum_miles = [0.0]
    for i in range(1, len(coords)):
        seg = haversine_miles(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1])
        cum_miles.append(cum_miles[-1] + seg)

    polyline_miles = cum_miles[-1] or max(total_miles, 0.1)

    # Target distances along polyline: 0, interval, 2*interval, ..., polyline_miles
    targets = [0.0]
    d = float(interval_miles)
    while d < polyline_miles - 0.5:
        targets.append(d)
        d += float(interval_miles)
    targets.append(polyline_miles)

    # Interpolate lat/lon at each target distance
    raw_points: list[dict[str, Any]] = []
    seg_idx = 0
    for target in targets:
        while seg_idx < len(cum_miles) - 2 and cum_miles[seg_idx + 1] < target:
            seg_idx += 1
        d0 = cum_miles[seg_idx]
        d1 = cum_miles[seg_idx + 1]
        if d1 <= d0:
            lat, lon = coords[seg_idx]
        else:
            t = max(0.0, min(1.0, (target - d0) / (d1 - d0)))
            lat = coords[seg_idx][0] + t * (coords[seg_idx + 1][0] - coords[seg_idx][0])
            lon = coords[seg_idx][1] + t * (coords[seg_idx + 1][1] - coords[seg_idx][1])

        fraction = target / polyline_miles
        milepost = fraction * total_miles
        eta_offset = fraction * total_duration
        eta_dt = departure_dt + timedelta(seconds=eta_offset)

        raw_points.append({
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "milepost": round(milepost, 1),
            "eta_offset_seconds": round(eta_offset),
            "eta_iso": eta_dt.isoformat(),
        })

    # Assign midpoint-to-midpoint segment miles so sum(segment_miles) == total_miles
    n = len(raw_points)
    for i, pt in enumerate(raw_points):
        if n == 1:
            seg_miles = total_miles
        elif i == 0:
            seg_miles = (raw_points[1]["milepost"] - pt["milepost"]) / 2.0
        elif i == n - 1:
            seg_miles = (pt["milepost"] - raw_points[i - 1]["milepost"]) / 2.0
        else:
            seg_miles = (raw_points[i + 1]["milepost"] - raw_points[i - 1]["milepost"]) / 2.0
        pt["index"] = i
        pt["segment_miles"] = round(max(0.0, seg_miles), 2)

    return raw_points
