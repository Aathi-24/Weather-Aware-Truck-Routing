import logging
from datetime import datetime, timezone

from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from .serializers import PlanRouteSerializer
from .services.geocoding import GeocodingError, geocode_location, search_locations
from .services.osrm import RoutingError, fetch_three_routes, sample_route_checkpoints
from .services.risk_engine import rank_routes, summarize_route_risk
from .services.weather import (
    WeatherError,
    build_corridor_heatmap,
    build_risk_segments,
    corridor_points,
    enrich_routes_with_weather,
    fetch_forecasts,
    forecast_days_for,
    required_end_time,
    scan_departure_windows,
)

logger = logging.getLogger(__name__)


class _IpThrottle(SimpleRateThrottle):
    """Per-client-IP rate limit; the rate comes from REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'][scope]."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PlanThrottle(_IpThrottle):
    scope = "plan"


class GeocodeThrottle(_IpThrottle):
    scope = "geocode"


def _error(message: str, http_status: int, code: str, **extra) -> Response:
    return Response({"error": message, "code": code, **extra}, status=http_status)


@api_view(["GET"])
def health_check(request):
    return Response({"status": "ok", "time": datetime.now(timezone.utc).isoformat()})


@api_view(["GET"])
@throttle_classes([GeocodeThrottle])
def geocode_suggest(request):
    """Autocomplete suggestions for the origin / destination inputs."""
    query = request.query_params.get("q", "")
    try:
        results = search_locations(query, limit=5)
    except GeocodingError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY, "geocoding_unavailable")
    return Response({"results": results})


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan_route(request):
    serializer = PlanRouteSerializer(data=request.data)
    if not serializer.is_valid():
        first_field, messages = next(iter(serializer.errors.items()))
        text = messages[0] if isinstance(messages, list) else str(messages)
        return _error(f"{first_field}: {text}", status.HTTP_400_BAD_REQUEST, "invalid_input", fields=serializer.errors)

    params = serializer.validated_data
    departure_dt: datetime = params["departure_time"]
    load_weight: float = params["load_weight"]
    interval: int = params["sample_interval_miles"]
    warnings: list[str] = list(params["warnings"])

    try:
        origin = geocode_location(params["origin"])
        destination = geocode_location(params["destination"])
        routes = fetch_three_routes(origin, destination)

        for route in routes:
            route["checkpoints"] = sample_route_checkpoints(route, interval, departure_dt)

        # One batched, cached, parallel forecast fetch covers checkpoints and heatmap together.
        checkpoint_coords = [(cp["lat"], cp["lon"]) for r in routes for cp in r["checkpoints"]]
        heat_points = corridor_points(routes)
        now = datetime.now(timezone.utc)
        days = forecast_days_for(required_end_time(routes, departure_dt), now)
        forecasts = fetch_forecasts(checkpoint_coords + heat_points, days)

        if enrich_routes_with_weather(routes, load_weight, forecasts):
            warnings.append("Part of this trip extends beyond the available forecast window; "
                            "the last forecast hour was used for those checkpoints.")

        for route in routes:
            route["summary"] = summarize_route_risk(route["checkpoints"], route["distance_miles"])
            route["arrival_iso"] = route["checkpoints"][-1]["eta_iso"] if route["checkpoints"] else None
            route["segments"] = build_risk_segments(route)

        ranked = rank_routes(routes)
        for route in ranked:
            via = f" (via {route['via']})" if route["via"] else ""
            route["name"] = f"Route {route['rank']}{via}"

        departure_options = scan_departure_windows(routes, forecasts, load_weight, departure_dt, now)
        heatmap = build_corridor_heatmap(heat_points, forecasts, departure_dt, load_weight)

        for route in ranked:  # internal-only fields
            route.pop("geometry_full", None)
            for cp in route["checkpoints"]:
                cp.pop("poly_mile", None)

        return Response({
            "origin": origin,
            "destination": destination,
            "departure_time": departure_dt.isoformat(),
            "load_weight": load_weight,
            "sample_interval_miles": interval,
            "routes": ranked,
            "departure_options": departure_options,
            "heatmap": heatmap,
            "warnings": warnings,
            "generated_at": now.isoformat(),
        })
    except GeocodingError as exc:
        return _error(str(exc), status.HTTP_400_BAD_REQUEST, "geocoding_failed")
    except RoutingError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY, "routing_failed")
    except WeatherError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY, "weather_failed")
    except Exception:  # noqa: BLE001 - last-resort guard; details go to logs, not to the client
        logger.exception("Unexpected error planning route")
        return _error("Something went wrong while planning this trip. Please try again.",
                      status.HTTP_500_INTERNAL_SERVER_ERROR, "internal_error")
