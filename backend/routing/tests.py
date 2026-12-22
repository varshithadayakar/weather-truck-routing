import os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import requests
from django.core.cache import cache
from django.test import Client, SimpleTestCase

from . import risk, services
from .views import forecast_days_for_trip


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
            patch("routing.views.forecast_days_for_trip", return_value=3),
            patch("routing.views.services.forecasts", return_value={}) as forecasts,
            patch("routing.views.build_route", return_value=planned_route),
            patch("routing.views.heatmap", return_value=[]) as heatmap,
        ):
            response = Client().post("/api/plan", data=payload, content_type="application/json")

        forecasts.assert_called_once_with([], 3)
        heatmap.assert_called_once_with([route], datetime.fromisoformat(departure).timestamp(),
                                        35000.0, 3)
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


class ForecastTests(SimpleTestCase):
    def tearDown(self):
        cache.clear()

    def test_forecast_days_cover_trip_and_heatmap_without_always_fetching_16_days(self):
        route = {"hours": 24}
        self.assertEqual(forecast_days_for_trip(3600, [route], 0), 3)
        self.assertEqual(forecast_days_for_trip(24 * 3600, [route], 23 * 3600), 4)
        self.assertEqual(forecast_days_for_trip(13 * 86400, [route], 0), 16)

    def test_forecasts_coarsen_points_and_reuse_sufficient_cache(self):
        points = [(39.70, -104.90), (39.74, -104.88)]
        self.assertEqual(services.cell(points[0]), services.cell(points[1]))

        def hourly(hours):
            return {
                "time": list(range(hours)),
                "wind_speed_10m": [0] * hours,
                "rain": [0] * hours,
                "showers": [0] * hours,
                "snowfall": [0] * hours,
            }

        with patch.dict(os.environ, {"OPEN_METEO_API_KEY": ""}):
            with patch("routing.services.get_json", side_effect=[
                {"hourly": hourly(72)}, {"hourly": hourly(120)}
            ]) as get_json:
                services.forecasts(points, 3)
                services.forecasts(points, 3)
                services.forecasts(points, 5)

        self.assertEqual(get_json.call_count, 2)
        self.assertEqual(
            [call.args[0] for call in get_json.call_args_list],
            ["https://api.open-meteo.com/v1/forecast"] * 2,
        )
        self.assertEqual(
            [call.args[1]["forecast_days"] for call in get_json.call_args_list],
            [3, 5],
        )
        self.assertNotIn("apikey", get_json.call_args.args[1])
        self.assertEqual(len(get_json.call_args.args[1]["latitude"].split(",")), 1)

    def test_customer_api_key_uses_private_endpoint_without_leaking_key_on_error(self):
        secret = "test-api-key"
        response = requests.Response()
        response.status_code = 429
        with patch.dict(os.environ, {"OPEN_METEO_API_KEY": secret}):
            with patch("routing.services.requests.get", return_value=response) as get:
                with self.assertRaisesRegex(
                    services.ServiceError, "rate limit reached \\(HTTP 429\\)"
                ) as error:
                    services.forecasts([(40.0, -105.0)], 1)

        self.assertEqual(
            get.call_args.args[0],
            "https://customer-api.open-meteo.com/v1/forecast",
        )
        self.assertEqual(get.call_args.kwargs["params"]["apikey"], secret)
        self.assertNotIn(secret, str(error.exception))

    def test_rate_limit_has_actionable_error(self):
        response = requests.Response()
        response.status_code = 429
        with patch("routing.services.requests.get", return_value=response) as get:
            with self.assertRaisesRegex(
                services.ServiceError,
                "rate limit reached \\(HTTP 429\\).*OPEN_METEO_API_KEY",
            ):
                services.get_json("https://api.open-meteo.com/v1/forecast", {})
        get.assert_called_once()

    def test_customer_api_rate_limit_points_to_account_quota(self):
        response = requests.Response()
        response.status_code = 429
        with patch("routing.services.requests.get", return_value=response):
            with self.assertRaisesRegex(
                services.ServiceError,
                "customer-api.open-meteo.com.*Check the API key's plan and quota",
            ):
                services.get_json("https://customer-api.open-meteo.com/v1/forecast", {})
