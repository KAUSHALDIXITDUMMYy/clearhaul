"""Request validation."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .geo import haversine

MAX_LOAD_LB = 80_000
MAX_DAYS_AHEAD = 10  # leaves room for a long trip inside the 16-day forecast


class PointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-85, max_value=85)
    lon = serializers.FloatField(min_value=-180, max_value=180)

    def to_internal_value(self, data):
        point = super().to_internal_value(data)
        return point["lat"], point["lon"]


class TripSerializer(serializers.Serializer):
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)

    def validate_departure(self, value):
        now = timezone.now()
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure is in the past.")
        if value > now + timedelta(days=MAX_DAYS_AHEAD):
            raise serializers.ValidationError(f"Departure must be within {MAX_DAYS_AHEAD} days.")
        return value.timestamp()


class PlanSerializer(TripSerializer):
    origin = PointSerializer()
    destination = PointSerializer()
    interval_mi = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate(self, data):
        if haversine(data["origin"], data["destination"]) < 1:
            raise serializers.ValidationError("Origin and destination are the same place.")
        return data


class HeatmapSerializer(TripSerializer):
    paths = serializers.ListField(
        child=serializers.ListField(child=PointSerializer(), min_length=2, max_length=400),
        min_length=1,
        max_length=3,
    )
