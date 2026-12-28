from django.test import SimpleTestCase

from trips.geo import TimedPath, backtrack_share, decode_polyline, difference, haversine


def straight(lat=40.0, lon=-100.0, count=51, dlat=0.0, dlon=0.1):
    points = [(lat + i * dlat, lon + i * dlon) for i in range(count)]
    miles = [0.0]
    for a, b in zip(points, points[1:]):
        miles.append(miles[-1] + haversine(a, b))
    return TimedPath(points, miles, [m * 60 for m in miles])  # 60 mph


class GeoTests(SimpleTestCase):
    def test_haversine_new_york_to_los_angeles(self):
        self.assertAlmostEqual(haversine((40.7128, -74.006), (34.0522, -118.2437)), 2446, delta=5)

    def test_decode_polyline_reference_example(self):
        points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
        self.assertEqual(points, [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])

    def test_position_and_time_along_path(self):
        path = straight()
        (lat, _), seconds = path.at(100)
        self.assertAlmostEqual(lat, 40.0)
        self.assertAlmostEqual(seconds, 6000)

    def test_simplify_keeps_length_and_time(self):
        path = straight()
        simple = path.simplified(5)
        self.assertLess(len(simple.points), len(path.points))
        self.assertEqual((simple.length, simple.duration), (path.length, path.duration))

    def test_difference(self):
        self.assertEqual(difference(straight(), straight()), 0)
        self.assertEqual(difference(straight(), straight(lat=41)), 1)

    def test_backtrack_detects_out_and_back_spur(self):
        out = straight()
        points = out.points + out.points[-2:-20:-1]
        miles = [i * 5.3 for i in range(len(points))]
        self.assertEqual(backtrack_share(out), 0)
        self.assertGreater(backtrack_share(TimedPath(points, miles, miles)), 0.1)
