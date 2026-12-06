"""Driver locations (API-073, FR-SYS-03) and presence (DOC-07 §8: online only with a
heartbeat in the last 60 s).

The latest position of each driver is kept in ``driver_locations`` and searched with PostGIS
for dispatch. Points with poor accuracy, from the future or older than the stored one are
ignored; a batch is applied in ``recorded_at`` order (TC-GPS-002, TC-GPS-004). Trip GPS
tracks: while the driver is on a trip, every usable point is also kept in
``trip_location_points`` (for the customer's map and the admin replay, FR-SYS-03), and the
caller publishes the new position to the trip's subscribers.
"""

import datetime as dt
import logging
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.bookings.api import trip_status
from telalaki.modules.drivers.api import current_trip_of
from telalaki.modules.tracking.live import LIVE_STATUSES
from telalaki.modules.tracking.models import DriverLocation, TripLocationPoint
from telalaki.modules.tracking.schemas import LocationPointIn

log = logging.getLogger("telalaki.tracking")

MAX_ACCURACY_M = 200  # [BASELINE] coarser fixes are not used for matching or geofences
PRESENCE = dt.timedelta(seconds=60)
CLOCK_SKEW = dt.timedelta(seconds=60)


def _point(lat: float, lng: float):  # type: ignore[no-untyped-def]
    return func.ST_GeogFromText(f"SRID=4326;POINT({lng!r} {lat!r})")


@dataclass(frozen=True)
class Ingested:
    accepted: int
    trip_id: uuid.UUID | None  # the driver's trip whose track got the points


def _decimal(value: float | None) -> Decimal | None:
    return Decimal(str(value)) if value is not None else None


async def ingest(
    session: AsyncSession, driver_id: uuid.UUID, points: list[LocationPointIn], now: dt.datetime
) -> Ingested:
    """Store the newest usable point and extend the current trip's track (the caller
    commits)."""
    usable = sorted(
        (
            p
            for p in points
            if (p.accuracy_m is None or p.accuracy_m <= MAX_ACCURACY_M)
            and p.recorded_at <= now + CLOCK_SKEW
        ),
        key=lambda p: p.recorded_at,
    )
    if not usable:
        return Ingested(0, None)
    latest = usable[-1]
    recorded_at = min(latest.recorded_at, now)
    values = {
        "driver_id": driver_id,
        "location": _point(latest.lat, latest.lng),
        "heading_deg": latest.heading_deg,
        "speed_mps": _decimal(latest.speed_mps),
        "accuracy_m": _decimal(latest.accuracy_m),
        "recorded_at": recorded_at,
        "updated_at": now,
    }
    stmt = insert(DriverLocation).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[DriverLocation.driver_id],
        set_={k: stmt.excluded[k] for k in values if k != "driver_id"},
        where=DriverLocation.recorded_at < stmt.excluded.recorded_at,
    )
    await session.execute(stmt)
    trip_id = await _extend_track(session, driver_id, usable, now)
    return Ingested(len(usable), trip_id)


async def _extend_track(
    session: AsyncSession, driver_id: uuid.UUID, points: list[LocationPointIn], now: dt.datetime
) -> uuid.UUID | None:
    trip_id = await current_trip_of(session, driver_id)
    if trip_id is None or await trip_status(session, trip_id) not in LIVE_STATUSES:
        return None
    rows = [
        {
            "trip_id": trip_id,
            "driver_id": driver_id,
            "recorded_at": min(p.recorded_at, now),
            "location": _point(p.lat, p.lng),
            "speed_mps": _decimal(p.speed_mps),
            "heading_deg": p.heading_deg,
            "accuracy_m": _decimal(p.accuracy_m),
            "is_mock": p.is_mock,
            "received_at": now,
        }
        for p in points
    ]
    try:
        async with session.begin_nested():  # a missing partition must not lose the position
            await session.execute(insert(TripLocationPoint).values(rows).on_conflict_do_nothing())
    except DBAPIError:
        log.exception("trip track insert failed", extra={"trip_id": str(trip_id)})
    return trip_id


@dataclass(frozen=True)
class Nearby:
    driver_id: uuid.UUID
    distance_m: int


async def nearby_present(
    session: AsyncSession,
    lat: float,
    lng: float,
    radius_m: int,
    now: dt.datetime,
    exclude: frozenset[uuid.UUID] = frozenset(),
) -> list[Nearby]:
    """Drivers with a fresh position within ``radius_m`` of the point, nearest first."""
    here = _point(lat, lng)
    distance = func.ST_Distance(DriverLocation.location, here)
    query = (
        select(DriverLocation.driver_id, distance)
        .where(
            func.ST_DWithin(DriverLocation.location, here, radius_m),
            DriverLocation.recorded_at >= now - PRESENCE,
        )
        .order_by(distance)
    )
    if exclude:
        query = query.where(DriverLocation.driver_id.not_in(exclude))
    return [Nearby(d, round(m)) for d, m in (await session.execute(query)).all()]


async def is_present(session: AsyncSession, driver_id: uuid.UUID, now: dt.datetime) -> bool:
    at = await session.scalar(
        select(DriverLocation.recorded_at).where(DriverLocation.driver_id == driver_id)
    )
    return at is not None and at >= now - PRESENCE


PARTITION_MONTHS_AHEAD = 3


async def ensure_partitions(session: AsyncSession) -> int:
    """Create the coming months' track partitions (DOC-09 §5); returns how many were new.
    Runs through the migrator-owned function, the only DDL the app role may trigger."""
    created = await session.scalar(
        select(func.ensure_trip_location_partitions(PARTITION_MONTHS_AHEAD))
    )
    await session.commit()
    return int(created or 0)
