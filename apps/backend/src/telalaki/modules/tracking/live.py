"""Where the driver of a trip is now (FR-CUS-18, FR-CUS-30, DOC-10 §11 ``trip.location``).

The position is the driver's latest usable fix while the trip is on the road. The ETA is a
straight-line estimate (with the detour factor used for offers) to the pickup before
pickup and to the drop-off after it; it is not a routed ETA (Google Routes is not
configured). A fix older than 2 minutes is reported as ``stale``.
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.integrations.routes import Point, estimated_duration_s, great_circle_m
from telalaki.modules.bookings.api import TripParties, stop_points
from telalaki.modules.tracking.models import DriverLocation

LIVE_STATUSES = (
    "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT", "ARRIVED_AT_DROPOFF",
    "DELIVERY_FAILED",
)  # fmt: skip
STALE_AFTER = dt.timedelta(minutes=2)
HEADING_TO = {"DRIVER_ASSIGNED": "PICKUP", "IN_TRANSIT": "DROPOFF"}
AT_STOP = ("ARRIVED_AT_PICKUP", "LOADING", "ARRIVED_AT_DROPOFF")


@dataclass(frozen=True)
class LivePosition:
    trip_id: uuid.UUID
    lat: float
    lng: float
    heading_deg: int | None
    recorded_at: dt.datetime
    eta_s: int | None
    stale: bool

    def as_event(self) -> dict[str, object]:
        return {
            "trip_id": str(self.trip_id),
            "lat": self.lat,
            "lng": self.lng,
            "heading_deg": self.heading_deg,
            "eta_s": self.eta_s,
            "recorded_at": self.recorded_at.isoformat(),
        }


async def live_position(
    session: AsyncSession, trip: TripParties, now: dt.datetime
) -> LivePosition | None:
    if trip.status not in LIVE_STATUSES or trip.driver_id is None:
        return None
    row = (
        await session.execute(
            select(
                func.ST_Y(func.geometry(DriverLocation.location)),
                func.ST_X(func.geometry(DriverLocation.location)),
                DriverLocation.heading_deg,
                DriverLocation.recorded_at,
            ).where(DriverLocation.driver_id == trip.driver_id)
        )
    ).one_or_none()
    if row is None:
        return None
    lat, lng, heading, recorded_at = row
    eta: int | None = None
    if trip.status in AT_STOP:
        eta = 0
    elif trip.status in HEADING_TO:
        target = (await stop_points(session, trip.id)).get(HEADING_TO[trip.status])
        if target is not None:
            eta = estimated_duration_s(great_circle_m(Point(lat, lng), Point(*target)))
    return LivePosition(
        trip.id, lat, lng, heading, recorded_at, eta, now - recorded_at > STALE_AFTER
    )
