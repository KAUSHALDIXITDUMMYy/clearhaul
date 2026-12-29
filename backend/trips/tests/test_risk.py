from django.test import SimpleTestCase

from trips.risk import Risk, Weather, assess, displayed, intensity, wind_risk


def weather(wind=0.0, rain=0.0, snow=0.0):
    return Weather(wind_mph=wind, gust_mph=wind, rain_in_hr=rain, snow_in_hr=snow)


class ThresholdTests(SimpleTestCase):
    def check(self, condition, cases):
        for value, expected in cases:
            with self.subTest(condition=condition, value=value):
                self.assertEqual(assess(weather(**{condition: value}), 10_000).level, expected)

    def test_wind(self):
        self.check("wind", [
            (0, Risk.LOW), (24.9, Risk.LOW), (25, Risk.MODERATE), (34.9, Risk.MODERATE),
            (35, Risk.HIGH), (44.9, Risk.HIGH), (45, Risk.SEVERE), (54.9, Risk.SEVERE),
            (55, Risk.NO_TRAVEL), (90, Risk.NO_TRAVEL),
        ])

    def test_rain(self):
        self.check("rain", [
            (0.09, Risk.LOW), (0.10, Risk.MODERATE), (0.25, Risk.HIGH),
            (0.50, Risk.SEVERE), (1.00, Risk.SEVERE), (1.004, Risk.NO_TRAVEL),
        ])

    def test_snow(self):
        self.check("snow", [
            (0.49, Risk.LOW), (0.5, Risk.MODERATE), (1.0, Risk.HIGH),
            (2.0, Risk.SEVERE), (3.0, Risk.SEVERE), (3.04, Risk.NO_TRAVEL),
        ])


class LoadRuleTests(SimpleTestCase):
    def test_load_rules(self):
        cases = [
            (55, 0, Risk.NO_TRAVEL),
            (45, 30_000, Risk.SEVERE), (45, 30_001, Risk.NO_TRAVEL), (54.9, 30_001, Risk.NO_TRAVEL),
            (35, 40_000, Risk.HIGH), (35, 40_001, Risk.SEVERE), (44.9, 45_000, Risk.SEVERE),
            (34.9, 45_000, Risk.MODERATE),
        ]
        for wind, load, expected in cases:
            with self.subTest(wind=wind, load=load):
                self.assertEqual(wind_risk(wind, load), expected)

    def test_load_does_not_affect_rain_or_snow(self):
        self.assertEqual(assess(weather(rain=0.3), 45_000).level, Risk.HIGH)
        self.assertEqual(assess(weather(snow=1.5), 45_000).level, Risk.HIGH)


class AssessTests(SimpleTestCase):
    def test_worst_condition_wins_and_is_named(self):
        result = assess(weather(wind=30, rain=0.6), 20_000)
        self.assertEqual((result.level, result.wind, result.rain), (Risk.SEVERE, Risk.MODERATE, Risk.SEVERE))
        self.assertEqual(result.reason, "0.60 in/hr rain")

    def test_reason_mentions_load_only_when_it_raised_the_level(self):
        self.assertIn("42,000 lb", assess(weather(wind=38), 42_000).reason)
        self.assertNotIn("lb", assess(weather(wind=38), 20_000).reason)

    def test_displayed_readings_never_contradict_the_level(self):
        cases = [
            ("rain", 1.004, 1.004), ("rain", 0.098, 0.098), ("rain", 0.304, 0.30),
            ("snow", 3.04, 3.04), ("snow", 1.52, 1.5), ("wind", 34.96, 34.96), ("wind", 30.04, 30.0),
        ]
        for condition, value, expected in cases:
            with self.subTest(condition=condition, value=value):
                self.assertEqual(displayed(value, condition), expected)
        self.assertEqual(assess(weather(rain=1.004), 0).reason, "1.004 in/hr rain")
        self.assertEqual(assess(weather(snow=3.04), 0).reason, "3.04 in/hr snow")

    def test_heatmap_agrees_with_the_level_at_the_edges(self):
        for reading in (
            weather(rain=1.0), weather(rain=1.004), weather(rain=0.4999), weather(snow=3.0),
            weather(snow=3.04), weather(wind=54.96), weather(wind=55),
        ):
            with self.subTest(reading=reading):
                self.assertEqual(int(round(intensity(reading, 0), 2)), assess(reading, 0).level)

    def test_heatmap_intensity_matches_level(self):
        for wind in range(0, 70):
            for rain in (0, 0.2, 0.7, 1.5):
                for load in (10_000, 35_000, 45_000):
                    w = weather(wind=wind, rain=rain, snow=wind / 20)
                    self.assertEqual(int(intensity(w, load)), assess(w, load).level)
