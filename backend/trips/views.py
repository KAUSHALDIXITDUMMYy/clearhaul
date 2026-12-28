from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import exception_handler as drf_exception_handler

from .errors import PlanningError
from .geocoding import search
from .heatmap import build_heatmap
from .planner import plan_trip
from .serializers import HeatmapSerializer, PlanSerializer


class _IpThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PlanThrottle(_IpThrottle):
    scope = "plan"


class GeocodeThrottle(_IpThrottle):
    scope = "geocode"


def _first_message(detail) -> str:
    while isinstance(detail, (dict, list)):
        detail = next(iter(detail.values() if isinstance(detail, dict) else detail))
    return str(detail)


def exception_handler(exc, context):
    """Every error reaches the client as {"error": "<sentence>"}."""
    if isinstance(exc, PlanningError):
        return Response({"error": str(exc)}, status=exc.status_code)
    response = drf_exception_handler(exc, context)
    if response is not None:
        response.data = {"error": _first_message(response.data)}
    return response


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
@throttle_classes([GeocodeThrottle])
def geocode(request):
    query = request.query_params.get("q", "").strip()[:200]
    return Response({"results": search(query) if len(query) >= 2 else []})


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan(request):
    serializer = PlanSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    return Response(
        plan_trip(
            data["origin"], data["destination"], data["departure"], data["load_lb"], data["interval_mi"]
        )
    )


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def heatmap(request):
    serializer = HeatmapSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    return Response(build_heatmap(data["paths"], data["departure"], data["load_lb"]))
