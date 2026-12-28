class PlanningError(Exception):
    """The trip cannot be planned as requested. The message is shown to the user."""

    status_code = 422


class UpstreamError(PlanningError):
    """A routing, weather or geocoding provider failed."""

    status_code = 502
