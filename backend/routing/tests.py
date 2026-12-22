from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import Client, SimpleTestCase

from . import risk


class RiskTests(SimpleTestCase):
    def test_wind_and_load_rules(self):
        cases = [(24.9, 0, 0), (25, 0, 1), (45, 30_000, 3), (45, 30_001, 4),
                 (35, 40_000, 2), (35, 40_001, 3), (55, 0, 4)]
        for wind, load, expected in cases:
            self.assertEqual(risk.wind_level(wind, load), expected, (wind, load))

    def test_precipitation_edges(self):
        self.assertEqual([risk.rain_level(x) for x in (0.09, 0.10, 1.00, 1.01)], [0, 1, 3, 4])
        self.assertEqual([risk.snow_level(x) for x in (0.4, 0.5, 3.0, 3.1)], [0, 1, 3, 4])

    def test_severe_miles_outrank_travel_time(self):
        slow = {"miles_by_level": [100, 0, 0, 0, 0], "average_risk": 0, "hours": 9}
        fast = {"miles_by_level": [90, 0, 0, 10, 0], "average_risk": 0.3, "hours": 2}
        self.assertLess(risk.rank_key(slow), risk.rank_key(fast))


class PlanApiTests(SimpleTestCase):
    def test_valid_plan_returns_json_without_external_services(self):
        departure = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        route = {"line": [(0, 0), (0, 1)], "miles": 69, "hours": 1.25}
        planned_route = {"summary": {
            "miles_by_level": [69, 0, 0, 0, 0],
            "average_risk": 0,
            "max_level": 0,
            "hours": 1.25,
        }}
        payload = {
            "origin": "Denver, CO",
            "destination": "Omaha, NE",
            "departure": departure,
            "load_lb": 35000,
            "interval": 25,
        }

        with (
            patch("routing.views.services.geocode", return_value=(0, 0)),
            patch("routing.views.services.three_routes", return_value=[route]),
            patch("routing.views.services.sample", return_value=[]),
            patch("routing.views.services.forecasts", return_value={}),
            patch("routing.views.build_route", return_value=planned_route),
            patch("routing.views.heatmap", return_value=[]),
        ):
            response = Client().post("/api/plan", data=payload, content_type="application/json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "routes": [planned_route],
            "heat": [],
            "recommended": 0,
        })

    def test_invalid_json_returns_json_error(self):
        response = Client().post("/api/plan", data="{invalid", content_type="application/json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {
            "error": "Check all fields. Departure must be between now and 13 days ahead."
        })
