from django.test import SimpleTestCase

from trips.recommend import RouteScore, explain, rank
from trips.risk import Risk


def score(route_id, no_travel=0.0, severe=0.0, high=0.0, average=0.0, hours=10.0):
    miles = {level: 0.0 for level in Risk}
    miles |= {Risk.NO_TRAVEL: no_travel, Risk.SEVERE: severe, Risk.HIGH: high}
    return RouteScore(route_id, miles, average, hours * 3600)


class RankTests(SimpleTestCase):
    def assertBest(self, expected, *scores):
        ranked = rank(list(scores))
        self.assertEqual(ranked[0].route_id, expected)
        return explain(ranked)

    def test_severe_miles_beat_everything_below(self):
        reason = self.assertBest(
            "B", score("A", severe=10, hours=5), score("B", high=90, average=2, hours=12)
        )
        self.assertIn("fewest Severe miles: 0 mi, against 10 mi on route A", reason)

    def test_then_high_miles(self):
        self.assertBest("B", score("A", high=30, average=0.2), score("B", high=10, average=0.9))

    def test_then_average_risk(self):
        self.assertBest("B", score("A", average=0.5, hours=8), score("B", average=0.2, hours=12))

    def test_then_time(self):
        reason = self.assertBest("B", score("A", hours=11), score("B", hours=10))
        self.assertIn("shortest travel time", reason)

    def test_tiny_average_difference_does_not_outweigh_time(self):
        self.assertBest("B", score("A", average=0.11, hours=15), score("B", average=0.13, hours=10))

    def test_no_travel_route_loses_to_any_travelable_route(self):
        self.assertBest("B", score("A", no_travel=1), score("B", severe=300, average=3, hours=20))
