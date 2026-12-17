"""Small, dependency-free geometry helpers shared by the routing services."""
import math

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344

LatLon = tuple[float, float]


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points in statute miles."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def cumulative_miles(coords: list[list[float]]) -> list[float]:
    """Running distance (miles) at every vertex of a [[lat, lon], ...] polyline."""
    cum = [0.0]
    for i in range(1, len(coords)):
        cum.append(cum[-1] + haversine_miles(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1]))
    return cum


def interpolate_at(coords: list[list[float]], cum: list[float], target: float, hint: int = 0) -> tuple[float, float, int]:
    """Point at `target` miles along the polyline. Returns (lat, lon, segment_index)."""
    last = len(cum) - 2
    idx = min(max(hint, 0), last)
    while idx < last and cum[idx + 1] < target:
        idx += 1
    d0, d1 = cum[idx], cum[idx + 1]
    if d1 <= d0:
        return coords[idx][0], coords[idx][1], idx
    t = max(0.0, min(1.0, (target - d0) / (d1 - d0)))
    lat = coords[idx][0] + t * (coords[idx + 1][0] - coords[idx][0])
    lon = coords[idx][1] + t * (coords[idx + 1][1] - coords[idx][1])
    return lat, lon, idx


def slice_polyline(coords: list[list[float]], cum: list[float], start: float, end: float) -> list[list[float]]:
    """Sub-polyline between two distances (miles) along the line, endpoints interpolated."""
    if end <= start or len(coords) < 2:
        return []
    lat0, lon0, i0 = interpolate_at(coords, cum, start)
    lat1, lon1, i1 = interpolate_at(coords, cum, end, hint=i0)
    out = [[lat0, lon0]]
    out.extend(coords[j] for j in range(i0 + 1, i1 + 1) if start < cum[j] < end)
    out.append([lat1, lon1])
    return out


def _perp_distance_miles(p: list[float], a: list[float], b: list[float]) -> float:
    """Approximate point-to-segment distance using a local equirectangular projection."""
    lat0 = math.radians(a[0])
    kx = math.cos(lat0) * 69.172
    ky = 69.0
    ax, ay = a[1] * kx, a[0] * ky
    bx, by = b[1] * kx, b[0] * ky
    px, py = p[1] * kx, p[0] * ky
    dx, dy = bx - ax, by - ay
    seg_len2 = dx * dx + dy * dy
    if seg_len2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify_polyline(coords: list[list[float]], tolerance_miles: float = 0.08) -> list[list[float]]:
    """Iterative Douglas-Peucker. Keeps map payloads small without visible change."""
    n = len(coords)
    if n < 3:
        return [list(c) for c in coords]
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        max_d, max_i = 0.0, -1
        for i in range(lo + 1, hi):
            d = _perp_distance_miles(coords[i], coords[lo], coords[hi])
            if d > max_d:
                max_d, max_i = d, i
        if max_d > tolerance_miles and max_i != -1:
            keep[max_i] = True
            stack.append((lo, max_i))
            stack.append((max_i, hi))
    return [[round(c[0], 5), round(c[1], 5)] for c, k in zip(coords, keep) if k]
