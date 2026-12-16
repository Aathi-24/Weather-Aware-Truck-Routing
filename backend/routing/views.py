from datetime import datetime, timezone

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .services.geocoding import GeocodingError, geocode_location
from .services.osrm import RoutingError, fetch_three_routes, sample_route_checkpoints
from .services.risk_engine import rank_routes, summarize_route_risk
from .services.weather import WeatherError, build_corridor_heatmap, enrich_routes_with_weather


VALID_INTERVALS = (10, 25, 50)


@api_view(["GET"])
def health_check(request):
    return Response({"status": "ok"})


@api_view(["POST"])
def plan_route(request):
    data = request.data
    origin_query = (data.get("origin") or "").strip()
    destination_query = (data.get("destination") or "").strip()

    if not origin_query or not destination_query:
        return Response(
            {"error": "Both origin and destination are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        load_weight = float(data.get("load_weight", 40000))
        if load_weight < 0:
            raise ValueError
    except (TypeError, ValueError):
        return Response(
            {"error": "load_weight must be a non-negative number (lbs)."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        interval_miles = int(data.get("sample_interval_miles", 25))
        if interval_miles not in VALID_INTERVALS:
            raise ValueError
    except (TypeError, ValueError):
        return Response(
            {"error": "sample_interval_miles must be 10, 25, or 50."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    dep_raw = data.get("departure_time")
    if dep_raw:
        try:
            dep_str = str(dep_raw).replace("Z", "+00:00")
            departure_dt = datetime.fromisoformat(dep_str)
            if departure_dt.tzinfo is None:
                departure_dt = departure_dt.replace(tzinfo=timezone.utc)
            departure_dt = departure_dt.astimezone(timezone.utc)
        except ValueError:
            return Response(
                {"error": "Invalid departure_time format. Use ISO 8601."},
                status=status.HTTP_400_BAD_REQUEST,
            )
    else:
        departure_dt = datetime.now(timezone.utc)

    try:
        origin = geocode_location(origin_query)
        destination = geocode_location(destination_query)
        routes = fetch_three_routes(origin, destination)

        for route in routes:
            route["checkpoints"] = sample_route_checkpoints(
                route=route,
                interval_miles=interval_miles,
                departure_dt=departure_dt,
            )

        enrich_routes_with_weather(routes, load_weight_lbs=load_weight)

        for route in routes:
            route["summary"] = summarize_route_risk(
                checkpoints=route["checkpoints"],
                total_miles=route["distance_miles"],
            )

        ranked_routes = rank_routes(routes)
        heatmap = build_corridor_heatmap(
            routes=ranked_routes,
            base_dt_utc=departure_dt,
            load_weight_lbs=load_weight,
        )

        return Response({
            "origin": origin,
            "destination": destination,
            "departure_time": departure_dt.isoformat(),
            "load_weight": load_weight,
            "sample_interval_miles": interval_miles,
            "routes": ranked_routes,
            "heatmap": heatmap,
        })
    except GeocodingError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except RoutingError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    except WeatherError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception as exc:
        return Response(
            {"error": f"Unexpected error planning route: {exc}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
