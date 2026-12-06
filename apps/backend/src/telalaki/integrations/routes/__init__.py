"""Route distance and duration for quotes (DOC-16 §2, DOC-17 §3).

Only the documented fallback is implemented: straight-line (great-circle) distance x 1.35,
flagged ``ESTIMATED``. The Google Routes adapter (``computeRoutes``, one call per quote
request) is not integrated yet: it needs the owner's Google Cloud project and API key
(ACT/Q items in DOC-17). Until then every quote is ``ESTIMATED`` and says so.
"""

import math
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

EARTH_RADIUS_M = 6_371_008.8  # mean radius (IUGG)
DETOUR_FACTOR = Decimal("1.35")  # DOC-16 §2 [BASELINE]
# Average urban speed for the estimated duration (ETA display; time is not priced by default,
# per_minute = 0). [PLACEHOLDER — NOT FOR PRODUCTION], to be replaced by Routes durations.
AVERAGE_SPEED_KMH = Decimal(20)


class DistanceSource(StrEnum):
    ROUTES = "ROUTES"
    ESTIMATED = "ESTIMATED"


@dataclass(frozen=True)
class Point:
    lat: float
    lng: float


@dataclass(frozen=True)
class Route:
    distance_m: int
    duration_s: int
    polyline: str | None
    source: DistanceSource

    @property
    def distance_km(self) -> Decimal:
        return Decimal(self.distance_m) / 1000

    @property
    def duration_min(self) -> Decimal:
        return Decimal(self.duration_s) / 60


def great_circle_m(a: Point, b: Point) -> float:
    """Haversine distance in metres."""
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dp, dl = p2 - p1, math.radians(b.lng - a.lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def estimated_route(a: Point, b: Point) -> Route:
    """DOC-16 §2 fallback: straight line x detour factor, average speed for the duration."""
    distance = int((Decimal(great_circle_m(a, b)) * DETOUR_FACTOR).to_integral_value())
    duration = int((Decimal(distance) * Decimal("3.6") / AVERAGE_SPEED_KMH).to_integral_value())
    return Route(distance, duration, None, DistanceSource.ESTIMATED)


def estimated_duration_s(straight_line_m: float) -> int:
    """Estimated drive time for a straight-line distance (pickup ETA on offers)."""
    distance = Decimal(straight_line_m) * DETOUR_FACTOR
    return int((distance * Decimal("3.6") / AVERAGE_SPEED_KMH).to_integral_value())
