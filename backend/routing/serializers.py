from datetime import datetime, timedelta, timezone

from rest_framework import serializers

VALID_INTERVALS = (10, 25, 50)
MAX_LOAD_LBS = 150_000
MAX_FORECAST_AHEAD = timedelta(days=14)


class PlanRouteSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200, trim_whitespace=True)
    destination = serializers.CharField(max_length=200, trim_whitespace=True)
    load_weight = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LBS, default=40000)
    sample_interval_miles = serializers.IntegerField(default=25)
    departure_time = serializers.DateTimeField(required=False, allow_null=True, default_timezone=timezone.utc)

    def validate_sample_interval_miles(self, value):
        if value not in VALID_INTERVALS:
            raise serializers.ValidationError("must be 10, 25, or 50.")
        return value

    def validate(self, attrs):
        now = datetime.now(timezone.utc)
        warnings = []
        departure = attrs.get("departure_time")
        if departure is None:
            departure = now
        departure = departure.astimezone(timezone.utc)

        if departure < now - timedelta(minutes=5):
            warnings.append("Departure time was in the past, so the current time was used instead.")
            departure = now
        elif departure < now:
            departure = now
        if departure > now + MAX_FORECAST_AHEAD:
            raise serializers.ValidationError(
                {"departure_time": "Weather forecasts are only available up to 14 days ahead."}
            )
        attrs["departure_time"] = departure
        attrs["warnings"] = warnings
        return attrs
