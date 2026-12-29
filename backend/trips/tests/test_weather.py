import time
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from trips import weather
from trips.errors import PlanningError
from trips.risk import Risk, assess
from trips.weather import HOUR, Forecast, get_forecasts, snap_points


def forecast(start=0, **series):
    base = {name: [0.0] * 4 for name in ("wind", "gust", "rain", "snow")}
    return Forecast(start=start, timezone="America/Denver", **(base | series))


class ForecastTests(SimpleTestCase):
    def test_wind_is_interpolated_between_hours(self):
        f = forecast(wind=[10, 20, 40, 40])
        self.assertAlmostEqual(f.at(1.5 * HOUR).wind_mph, 30)

    def test_precipitation_uses_the_total_ending_after_the_moment(self):
        # The stamp at hour 2 holds what fell between hour 1 and hour 2.
        f = forecast(rain=[0, 0, 0.6, 0])
        self.assertEqual(f.at(1.25 * HOUR).rain_in_hr, 0.6)
        self.assertEqual(f.at(2.25 * HOUR).rain_in_hr, 0)

    def test_risk_judges_the_unrounded_forecast(self):
        cases = [
            ("rain", 1.004, Risk.NO_TRAVEL), ("rain", 1.0, Risk.SEVERE), ("rain", 0.098, Risk.LOW),
            ("snow", 3.04, Risk.NO_TRAVEL), ("snow", 3.0, Risk.SEVERE), ("snow", 0.46, Risk.LOW),
            ("wind", 54.96, Risk.SEVERE), ("wind", 55.0, Risk.NO_TRAVEL), ("wind", 34.96, Risk.MODERATE),
        ]
        for condition, value, expected in cases:
            with self.subTest(condition=condition, value=value):
                reading = forecast(**{condition: [value] * 4}).at(0.5 * HOUR)
                self.assertEqual(assess(reading, 10_000).level, expected)

    def test_floating_point_noise_does_not_change_the_level(self):
        f = forecast(rain=[1.0000000000000002] * 4)
        self.assertEqual(assess(f.at(0), 10_000).level, Risk.SEVERE)

    def test_missing_or_out_of_range_data_is_none(self):
        self.assertIsNone(forecast().at(-1))
        self.assertIsNone(forecast().at(3 * HOUR))
        self.assertIsNone(forecast(wind=[1, None, 1, 1]).at(0.5 * HOUR))


class FetchTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_locations_are_fetched_once(self):
        with patch.object(weather, "_request", side_effect=lambda b, d: [forecast()] * len(b)) as request:
            until = time.time() + 5 * HOUR
            get_forecasts([(1, 1), (1, 1), (2, 2)], until)
            get_forecasts([(1, 1), (2, 2)], until)
        request.assert_called_once()
        self.assertEqual(len(request.call_args.args[0]), 2)

    def test_trip_beyond_the_forecast_is_rejected(self):
        with self.assertRaises(PlanningError):
            get_forecasts([(1, 1)], time.time() + 17 * 24 * HOUR)

    def test_snapping_respects_the_quota(self):
        points = [(30 + i * 0.01, -100 + i * 0.02) for i in range(2000)]
        self.assertLessEqual(len(set(snap_points(points))), weather.MAX_CHECKPOINT_LOCATIONS)
