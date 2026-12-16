import re
from typing import Any

import requests


COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


class GeocodingError(Exception):
    pass


def geocode_location(query: str) -> dict[str, Any]:
    """Resolve an address, city, or 'lat,lon' string into coordinates."""
    if not query or not query.strip():
        raise GeocodingError("Location query cannot be empty.")

    coord_match = COORD_RE.match(query)
    if coord_match:
        lat = float(coord_match.group(1))
        lon = float(coord_match.group(2))
        return {
            "lat": lat,
            "lon": lon,
            "display_name": f"{lat:.4f}, {lon:.4f}",
        }

    # Primary: Nominatim (supports full addresses, cities, states, landmarks)
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query.strip(), "format": "json", "limit": 1},
            headers={"User-Agent": "WeatherAwareTruckRouting/1.0"},
            timeout=10,
        )
        if resp.ok:
            results = resp.json()
            if results:
                top = results[0]
                return {
                    "lat": float(top["lat"]),
                    "lon": float(top["lon"]),
                    "display_name": top.get("display_name", query.strip()),
                }
    except requests.RequestException:
        pass

    # Fallback: Open-Meteo Geocoding API
    try:
        city_part = query.split(",")[0].strip()
        resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city_part, "count": 1, "format": "json"},
            timeout=10,
        )
        if resp.ok:
            data = resp.json()
            results = data.get("results") or []
            if results:
                top = results[0]
                parts = [top.get("name"), top.get("admin1"), top.get("country")]
                display = ", ".join(p for p in parts if p)
                return {
                    "lat": float(top["latitude"]),
                    "lon": float(top["longitude"]),
                    "display_name": display or query.strip(),
                }
    except requests.RequestException as exc:
        raise GeocodingError(f"Geocoding service unreachable for '{query}': {exc}") from exc

    raise GeocodingError(f"Could not find location: '{query}'. Try a city and state (e.g. 'Chicago, IL').")
