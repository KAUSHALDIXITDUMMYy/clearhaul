import json
import time
from datetime import UTC, datetime
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from trips import heatmap, planner
from trips.planner import checkpoint_miles
from trips.routing import RouteSet
from trips.weather import HOUR, Forecast

from .test_routing import route


def stormy_north(locations, until):
    """Calm at 40 N, but 38 mph wind everywhere north of 40.5 N, from two hours in."""
    start = int(time.time() // HOUR) * HOUR
    result = {}
    for lat, lon in locations:
        wind = [10, 10, *[38 if lat > 40.5 else 10] * 70]
        zeros = [0.0] * 72
        result[(lat, lon)] = Forecast(start, "America/Chicago", wind, wind, zeros, zeros)
    return result


class ApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def post(self, url, **overrides):
        body = {
            "origin": {"lat": 40, "lon": -100},
            "destination": {"lat": 40, "lon": -95},
            "departure": datetime.fromtimestamp(time.time() + 60, UTC).isoformat(),
            "load_lb": 42_000,
            "interval_mi": 25,
        } | overrides
        return self.client.post(url, json.dumps(body), content_type="application/json")

    def plan(self, **overrides):
        routes = RouteSet([route(41.0), route(40.0, 1.2), route(42.0, 1.3)], truck_aware=True)
        with (
            patch.object(planner, "find_routes", return_value=routes),
            patch.object(planner, "get_forecasts", side_effect=stormy_north),
        ):
            response = self.post("/api/plan/", **overrides)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_calm_route_beats_the_faster_stormy_one(self):
        plan = self.plan()
        self.assertEqual(plan["recommended_id"], "B")
        self.assertIn("fewest Severe miles", plan["reason"])
        self.assertTrue(plan["travelable"])

    def test_risk_uses_the_weather_at_arrival_time(self):
        stormy = self.plan()["routes"][0]["checkpoints"]
        self.assertEqual(stormy[0]["level"], 0)  # wind has not risen yet at departure
        self.assertEqual(stormy[-1]["level"], 3)  # 38 mph + 42,000 lb = Severe on arrival

    def test_load_weight_changes_the_risk(self):
        self.assertEqual(self.plan(load_lb=20_000)["routes"][0]["worst_level"], 2)
        self.assertEqual(self.plan(load_lb=42_000)["routes"][0]["worst_level"], 3)

    def test_segments_cover_the_whole_path_and_miles_add_up(self):
        for r in self.plan(interval_mi=10)["routes"]:
            segments = r["path"]["segments"]
            self.assertEqual(segments[0]["start"], 0)
            self.assertEqual(segments[-1]["end"], len(r["path"]["coordinates"]) - 1)
            for a, b in zip(segments, segments[1:]):
                self.assertEqual(a["end"], b["start"])
            self.assertAlmostEqual(sum(r["miles_by_level"]), r["distance_mi"], delta=0.3)

    def test_checkpoint_miles(self):
        self.assertEqual(checkpoint_miles(120, 50), [0, 50, 100, 120])
        self.assertEqual(checkpoint_miles(100, 50), [0, 50, 100])
        self.assertEqual(checkpoint_miles(100.2, 50), [0, 50, 100.2])
        self.assertEqual(checkpoint_miles(8, 50), [0, 8])

    def test_validation(self):
        for overrides, message in [
            ({"departure": "2020-01-01T00:00:00Z"}, "past"),
            ({"departure": "2099-01-01T00:00:00Z"}, "within"),
            ({"load_lb": -1}, "greater"),
            ({"interval_mi": 7}, "not a valid choice"),
            ({"destination": {"lat": 40, "lon": -100}}, "same place"),
        ]:
            with self.subTest(overrides=overrides):
                response = self.post("/api/plan/", **overrides)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.json()["error"])

    def test_heatmap_shape(self):
        path = [{"lat": 40, "lon": -100 + i / 2} for i in range(11)]
        with patch.object(heatmap, "get_forecasts", side_effect=stormy_north):
            response = self.post("/api/heatmap/", paths=[path])
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertLessEqual(len(data["cells"]), heatmap.MAX_CELLS)
        for layer in data["layers"].values():
            self.assertEqual(len(layer), 49)
            self.assertTrue(all(len(hour) == len(data["cells"]) for hour in layer))
