from datetime import datetime, timezone

from django.test import TestCase

from routing.services.osrm import sample_route_checkpoints
from routing.services.risk_engine import (
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint_risk,
    rank_routes,
)


class RiskEngineTests(TestCase):
    def test_wind_thresholds_and_load_rules(self):
        # Standard thresholds (light load: 20,000 lb)
        self.assertEqual(classify_wind(24.9, 20000)[0], "Low")
        self.assertEqual(classify_wind(25.0, 20000)[0], "Moderate")
        self.assertEqual(classify_wind(34.9, 20000)[0], "Moderate")
        self.assertEqual(classify_wind(35.0, 20000)[0], "High")
        self.assertEqual(classify_wind(44.9, 20000)[0], "High")
        self.assertEqual(classify_wind(45.0, 20000)[0], "Severe")
        self.assertEqual(classify_wind(54.9, 20000)[0], "Severe")
        self.assertEqual(classify_wind(55.0, 20000)[0], "No Travel")

        # Load rule: 35-44 mph + >40,000 lb -> Severe
        self.assertEqual(classify_wind(38.0, 40000)[0], "High")
        risk_heavy, rule_heavy = classify_wind(38.0, 40001)
        self.assertEqual(risk_heavy, "Severe")
        self.assertIsNotNone(rule_heavy)

        # Load rule: 45-54 mph + >30,000 lb -> No Travel
        self.assertEqual(classify_wind(48.0, 30000)[0], "Severe")
        risk_med, rule_med = classify_wind(48.0, 30001)
        self.assertEqual(risk_med, "No Travel")
        self.assertIsNotNone(rule_med)

        # >= 55 mph -> No Travel for any load
        self.assertEqual(classify_wind(55.0, 0)[0], "No Travel")

    def test_rain_and_snow_thresholds(self):
        self.assertEqual(classify_rain(0.09), "Low")
        self.assertEqual(classify_rain(0.10), "Moderate")
        self.assertEqual(classify_rain(0.25), "High")
        self.assertEqual(classify_rain(0.50), "Severe")
        self.assertEqual(classify_rain(1.00), "Severe")
        self.assertEqual(classify_rain(0.0999), "Low")  # classification must use raw, unrounded values
        self.assertEqual(classify_rain(1.01), "No Travel")

        self.assertEqual(classify_snow(0.4), "Low")
        self.assertEqual(classify_snow(0.5), "Moderate")
        self.assertEqual(classify_snow(1.0), "High")
        self.assertEqual(classify_snow(2.0), "Severe")
        self.assertEqual(classify_snow(3.0), "Severe")
        self.assertEqual(classify_snow(3.1), "No Travel")

    def test_overall_checkpoint_risk_takes_max(self):
        res = evaluate_checkpoint_risk(wind_mph=10, rain_in_hr=0.6, snow_in_hr=0.0, load_weight_lbs=45000)
        self.assertEqual(res.overall_risk, "Severe")
        self.assertEqual(res.risk_score, 4)

    def test_route_recommendation_priority(self):
        routes = [
            {
                "id": "r-fast-risky",
                "duration_seconds": 3600,
                "duration_text": "1h 0m",
                "summary": {"no_travel_miles": 0, "severe_miles": 25.0, "high_miles": 0.0, "avg_risk": 1.5},
            },
            {
                "id": "r-safe-slower",
                "duration_seconds": 4800,
                "duration_text": "1h 20m",
                "summary": {"no_travel_miles": 0, "severe_miles": 0.0, "high_miles": 10.0, "avg_risk": 1.8},
            },
            {
                "id": "r-safest-best",
                "duration_seconds": 5400,
                "duration_text": "1h 30m",
                "summary": {"no_travel_miles": 0, "severe_miles": 0.0, "high_miles": 0.0, "avg_risk": 1.2},
            },
        ]
        ranked = rank_routes(routes)
        self.assertEqual(ranked[0]["id"], "r-safest-best")
        self.assertTrue(ranked[0]["is_recommended"])
        self.assertEqual(ranked[1]["id"], "r-safe-slower")
        self.assertEqual(ranked[2]["id"], "r-fast-risky")

    def test_checkpoint_sampling_intervals(self):
        route = {
            "distance_miles": 100.0,
            "duration_seconds": 6000,
            "geometry": [[41.8781, -87.6298], [41.8781, -85.6890]],  # ~100 miles east
        }
        dep = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
        for interval in (10, 25, 50):
            cps = sample_route_checkpoints(route, interval, dep)
            self.assertGreaterEqual(len(cps), 3)
            total_seg = sum(cp["segment_miles"] for cp in cps)
            self.assertAlmostEqual(total_seg, 100.0, places=1)
            self.assertEqual(cps[0]["milepost"], 0.0)
            self.assertEqual(cps[-1]["milepost"], 100.0)
