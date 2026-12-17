"""Geocoding via Nominatim (primary) with an Open-Meteo fallback. Results are cached."""
import hashlib
import re
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
USER_AGENT = "WeatherAwareTruckRouting/1.0 (assessment project)"


class GeocodingError(Exception):
    pass


def _cache_key(prefix: str, query: str) -> str:
    return f"geo:{prefix}:{hashlib.sha1(query.strip().lower().encode()).hexdigest()}"


def _parse_coordinates(query: str) -> dict[str, Any] | None:
    m = COORD_RE.match(query)
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise GeocodingError(f"Coordinates out of range: {lat}, {lon}.")
    return {"lat": lat, "lon": lon, "display_name": f"{lat:.4f}, {lon:.4f}"}


def _nominatim(query: str, limit: int) -> list[dict[str, Any]]:
    resp = requests.get(
        settings.ROUTING["NOMINATIM_URL"],
        params={"q": query, "format": "json", "limit": limit},
        headers={"User-Agent": USER_AGENT},
        timeout=10,
    )
    if not resp.ok:
        return []
    return [
        {"lat": float(r["lat"]), "lon": float(r["lon"]), "display_name": r.get("display_name", query)}
        for r in resp.json()
    ]


def _open_meteo_geocode(query: str, limit: int) -> list[dict[str, Any]]:
    resp = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": query.split(",")[0].strip(), "count": limit, "format": "json"},
        timeout=10,
    )
    if not resp.ok:
        return []
    out = []
    for top in resp.json().get("results") or []:
        parts = [top.get("name"), top.get("admin1"), top.get("country")]
        out.append({
            "lat": float(top["latitude"]),
            "lon": float(top["longitude"]),
            "display_name": ", ".join(p for p in parts if p),
        })
    return out


def search_locations(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Candidate matches for a free-text query (used for autocomplete)."""
    query = (query or "").strip()
    if len(query) < 2:
        return []
    key = _cache_key(f"s{limit}", query)
    cached = cache.get(key)
    if cached is not None:
        return cached

    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for provider in (_nominatim, _open_meteo_geocode):
        try:
            results = provider(query, limit)
        except requests.RequestException as exc:
            errors.append(str(exc))
            continue
        if results:
            break
    if not results and len(errors) == 2:
        raise GeocodingError("Geocoding service is unreachable right now. Please try again.")
    cache.set(key, results, settings.ROUTING["GEOCODE_CACHE_SECONDS"] if results else 300)
    return results


def geocode_location(query: str) -> dict[str, Any]:
    """Resolve an address, city, or 'lat,lon' string into coordinates."""
    if not query or not query.strip():
        raise GeocodingError("Location query cannot be empty.")
    coords = _parse_coordinates(query)
    if coords:
        return coords
    matches = search_locations(query, limit=1)
    if matches:
        return matches[0]
    raise GeocodingError(f"Could not find location: '{query.strip()}'. Try a city and state (e.g. 'Chicago, IL').")
