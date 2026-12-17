"""Integration-style tests: external APIs (OSRM, Open-Meteo, Nominatim) are mocked."""
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from routing.geo import cumulative_miles, simplify_polyline, slice_polyline
from routing.services import weather
from routing.services.risk_engine import summarize_route_risk


def make_forecast(start: datetime, hours: int, wind=10.0, rain=0.0, snow=0.0, showers=0.0):
    times = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(hours)]
    return {
        "hourly_units": {"snowfall": "inch", "temperature_2m": "°F"},
        "hourly": {
            "time": times,
            "wind_speed_10m": [wind] * hours,
            "wind_gusts_10m": [wind + 8] * hours,
            "rain": [rain] * hours,
            "showers": [showers] * hours,
            "snowfall": [snow] * hours,
            "temperature_2m": [40.0] * hours,
            "weather_code": [0] * hours,
        },
    }


class WeatherReadingTests(SimpleTestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 16, 0, 0, tzinfo=timezone.utc)

    def test_picks_nearest_hour(self):
        f = make_forecast(self.start, 48)
        f["hourly"]["wind_speed_10m"][5] = 33.0
        raw, extrapolated = weather.raw_weather_at(f, self.start + timedelta(hours=5, minutes=20))
        self.assertEqual(raw["wind_mph"], 33.0)
        self.assertFalse(extrapolated)

    def test_rain_includes_showers(self):
        f = make_forecast(self.start, 24, rain=0.06, showers=0.06)
        raw, _ = weather.raw_weather_at(f, self.start)
        self.assertAlmostEqual(raw["rain_in_hr"], 0.12)  # Moderate, not Low

    def test_beyond_window_is_flagged_not_silent(self):
        f = make_forecast(self.start, 24)
        _, extrapolated = weather.raw_weather_at(f, self.start + timedelta(hours=60))
        self.assertTrue(extrapolated)

    def test_snowfall_cm_is_converted(self):
        f = make_forecast(self.start, 24, snow=2.54)
        f["hourly_units"]["snowfall"] = "cm"
        raw, _ = weather.raw_weather_at(f, self.start)
        self.assertAlmostEqual(raw["snow_in_hr"], 1.0)


class GeometryTests(SimpleTestCase):
    LINE = [[41.0, -87.0 + i * 0.01] for i in range(0, 101)]  # ~52 miles due east

    def test_simplify_straight_line_keeps_endpoints_only(self):
        out = simplify_polyline(self.LINE)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0], [41.0, -87.0])

    def test_slice_polyline(self):
        cum = cumulative_miles(self.LINE)
        piece = slice_polyline(self.LINE, cum, 10, 20)
        self.assertGreaterEqual(len(piece), 2)
        self.assertAlmostEqual(cumulative_miles(piece)[-1], 10.0, places=1)


class SummaryTests(SimpleTestCase):
    def test_miles_sum_to_total(self):
        cps = [
            {"segment_miles": 10, "milepost": 0, "risk": {"overall_risk": "Low", "risk_score": 1}},
            {"segment_miles": 20, "milepost": 20, "risk": {"overall_risk": "Severe", "risk_score": 4}},
            {"segment_miles": 10, "milepost": 40, "risk": {"overall_risk": "High", "risk_score": 3}},
        ]
        s = summarize_route_risk(cps, 40)
        self.assertEqual((s["low_miles"], s["severe_miles"], s["high_miles"]), (10, 20, 10))
        self.assertEqual(s["max_risk"], "Severe")
        self.assertEqual(s["worst_milepost"], 20)
        self.assertAlmostEqual(s["avg_risk"], (1 * 10 + 4 * 20 + 3 * 10) / 40, places=2)


def fake_osrm_routes(origin, destination):
    def line(offset):
        # ~80 miles east, with a bulge so the three routes differ
        return [[41.0 + offset * (1 - abs(i - 50) / 50), -88.0 + i * 0.02] for i in range(101)]

    out = []
    for i, off in enumerate((0.0, 0.15, -0.15)):
        full = line(off)
        miles = 80 + i * 6
        out.append({
            "id": f"route-{i + 1}",
            "via": f"I-{80 + i}",
            "distance_miles": float(miles),
            "duration_seconds": 4800 + i * 600,
            "duration_text": "1h 20m",
            "geometry_full": full,
            "geometry": simplify_polyline(full),
        })
    return out


class PlanRouteApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        self.dep = now + timedelta(hours=1)
        self.forecast_start = now.replace(hour=0)

    def _post(self, payload, wind=10.0, rain=0.0, snow=0.0):
        def fake_fetch(coords, days):
            f = make_forecast(self.forecast_start, days * 24, wind=wind, rain=rain, snow=snow)
            return {weather.snap(*c): f for c in coords}

        with mock.patch("routing.views.geocode_location", side_effect=lambda q: {"lat": 41.0, "lon": -88.0, "display_name": q}), \
             mock.patch("routing.views.fetch_three_routes", side_effect=fake_osrm_routes), \
             mock.patch("routing.views.fetch_forecasts", side_effect=fake_fetch):
            return self.client.post("/api/plan-route/", payload, format="json")

    def payload(self, **kw):
        base = {"origin": "A", "destination": "B", "load_weight": 42000,
                "sample_interval_miles": 25, "departure_time": self.dep.isoformat()}
        base.update(kw)
        return base

    def test_happy_path_shape(self):
        resp = self._post(self.payload())
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual([r["rank"] for r in data["routes"]], [1, 2, 3])
        self.assertEqual(sum(r["is_recommended"] for r in data["routes"]), 1)
        for r in data["routes"]:
            self.assertTrue(r["name"].startswith(f"Route {r['rank']}"))
            self.assertTrue(r["segments"])
            self.assertNotIn("geometry_full", r)
            self.assertIsNotNone(r["arrival_iso"])
            for cp in r["checkpoints"]:
                self.assertNotIn("poly_mile", cp)
                self.assertIn("gust_mph", cp["weather"])
        self.assertEqual(len(data["departure_options"]), 13)
        hm = data["heatmap"]
        self.assertEqual(hm["hour_count"], 49)
        self.assertEqual(len(hm["points"][0]["frames"]), 49)
        self.assertEqual(len(hm["points"][0]["frames"][0]), 4)

    def test_checkpoint_intervals(self):
        for interval, expected_min in ((10, 9), (25, 4), (50, 3)):
            data = self._post(self.payload(sample_interval_miles=interval)).json()
            self.assertGreaterEqual(len(data["routes"][0]["checkpoints"]), expected_min)

    def test_heavy_load_in_wind_is_no_travel(self):
        data = self._post(self.payload(load_weight=45000), wind=48.0).json()
        self.assertTrue(all(r["summary"]["no_travel_miles"] > 0 for r in data["routes"]))
        light = self._post(self.payload(load_weight=20000), wind=48.0).json()
        self.assertTrue(all(r["summary"]["no_travel_miles"] == 0 and r["summary"]["severe_miles"] > 0 for r in light["routes"]))

    def test_etas_increase_along_route(self):
        data = self._post(self.payload()).json()
        etas = [cp["eta_iso"] for cp in data["routes"][0]["checkpoints"]]
        self.assertEqual(etas, sorted(etas))
        self.assertEqual(etas[0], self.dep.isoformat())

    def test_validation_errors(self):
        for bad in ({"origin": ""}, {"load_weight": -5}, {"load_weight": 999999},
                    {"sample_interval_miles": 30}, {"departure_time": "not-a-date"},
                    {"departure_time": (self.dep + timedelta(days=30)).isoformat()}):
            resp = self._post(self.payload(**bad))
            self.assertEqual(resp.status_code, 400, bad)
            self.assertEqual(resp.json()["code"], "invalid_input")

    def test_past_departure_is_clamped_with_warning(self):
        data = self._post(self.payload(departure_time=(self.dep - timedelta(days=2)).isoformat())).json()
        self.assertTrue(any("past" in w for w in data["warnings"]))

    def test_upstream_failure_is_reported_cleanly(self):
        from routing.services.osrm import RoutingError
        with mock.patch("routing.views.geocode_location", return_value={"lat": 1, "lon": 1, "display_name": "x"}), \
             mock.patch("routing.views.fetch_three_routes", side_effect=RoutingError("No drivable route")):
            resp = self.client.post("/api/plan-route/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 502)
        self.assertEqual(resp.json()["code"], "routing_failed")

    def test_unexpected_error_does_not_leak_details(self):
        with mock.patch("routing.views.geocode_location", side_effect=RuntimeError("secret internals")):
            resp = self.client.post("/api/plan-route/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 500)
        self.assertNotIn("secret", resp.content.decode())

    def test_health_and_geocode_endpoints(self):
        self.assertEqual(self.client.get("/api/health/").status_code, 200)
        with mock.patch("routing.views.search_locations", return_value=[{"lat": 1, "lon": 2, "display_name": "X"}]):
            resp = self.client.get("/api/geocode/?q=chi")
        self.assertEqual(resp.json()["results"][0]["display_name"], "X")


class ThrottleTests(SimpleTestCase):
    def test_plan_endpoint_is_rate_limited(self):
        from rest_framework.throttling import SimpleRateThrottle
        cache.clear()
        client = APIClient()
        with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, {"plan": "2/min"}):
            codes = [client.post("/api/plan-route/", {"origin": ""}, format="json").status_code for _ in range(4)]
        self.assertEqual(codes[:2], [400, 400])
        self.assertEqual(codes[2:], [429, 429])
