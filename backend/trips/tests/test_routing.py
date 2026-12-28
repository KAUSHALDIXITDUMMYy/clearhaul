from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from trips import routing
from trips.errors import UpstreamError
from trips.geo import TimedPath
from trips.routing import EngineUnavailable, Route, _build_route, _name_routes, _road_label, _Step, find_routes

from .test_geo import straight

ORIGIN, DESTINATION = (40.0, -100.0), (40.0, -95.0)


def route(lat, slowdown=1.0):
    path = straight(lat=lat)
    return Route(TimedPath(path.points, path.miles, [s * slowdown for s in path.seconds]), {f"R{lat}": 100})


class FindRoutesTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_near_duplicates_are_replaced_by_detours(self):
        def fetch(self, origin, destination, via=None):
            return [route(round(via[0], 1), 1.2)] if via else [route(40.0), route(40.001, 1.05)]

        with patch.object(routing.Valhalla, "fetch", fetch):
            result = find_routes(ORIGIN, DESTINATION, 20_000)
        names = [r.name for r in result.routes]
        self.assertEqual(len(names), 3)
        self.assertNotIn("R40.001", names)
        self.assertTrue(result.truck_aware)

    def test_very_slow_detours_are_dropped(self):
        def fetch(self, origin, destination, via=None):
            return [route(round(via[0], 1), 2.0)] if via else [route(40.0)]

        with patch.object(routing.Valhalla, "fetch", fetch):
            self.assertEqual(len(find_routes(ORIGIN, DESTINATION, 20_000).routes), 1)

    def test_falls_back_to_osrm_and_says_so(self):
        three = [route(40.0), route(41.0), route(42.0)]
        with (
            patch.object(routing.Valhalla, "fetch", side_effect=EngineUnavailable("down")),
            patch.object(routing.Osrm, "fetch", return_value=three),
        ):
            result = find_routes(ORIGIN, DESTINATION, 20_000)
        self.assertEqual((len(result.routes), result.truck_aware), (3, False))

    def test_all_engines_down(self):
        with (
            patch.object(routing.Valhalla, "fetch", side_effect=EngineUnavailable("down")),
            patch.object(routing.Osrm, "fetch", side_effect=EngineUnavailable("down")),
            self.assertRaises(UpstreamError),
        ):
            find_routes(ORIGIN, DESTINATION, 20_000)


class BuildRouteTests(SimpleTestCase):
    def test_step_totals_are_preserved(self):
        built = _build_route([
            _Step([(40, -100), (40, -99.5), (40, -99)], 53.0, 3000, ["I-80"]),
            _Step([(40, -99), (40.5, -99)], 35.0, 4000, ["US-6"]),
        ])
        self.assertAlmostEqual(built.path.length, 88)
        self.assertAlmostEqual(built.path.duration, 7000)
        self.assertAlmostEqual(built.path.at(53.0)[1], 3000)
        self.assertEqual(built.road_miles, {"I-80": 53.0, "US-6": 35.0})

    def test_names_show_what_sets_a_route_apart(self):
        path = straight()
        roads = [{"I-80": 700, "I-76": 180}, {"I-80": 500, "I-76": 180, "I-88": 150}]
        names = [r.name for r in _name_routes([Route(path, miles) for miles in roads])]
        self.assertEqual(names, ["I-80 / I-76", "I-80 / I-88"])

    def test_road_labels(self):
        self.assertEqual(_road_label("I 80 East"), "I-80")
        self.assertEqual(_road_label("US 6"), "US-6")
        self.assertEqual(_road_label("North Valley Highway"), "North Valley Highway")
