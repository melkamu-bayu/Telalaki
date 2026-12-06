"""Driver locations (API-073, FR-SYS-03) and presence (DOC-07 §8: online only with a
heartbeat in the last 60 s).

The latest position of each driver is kept in ``driver_locations`` and searched with PostGIS
for dispatch. Points with poor accuracy, from the future or older than the stored one are
ignored; a batch is applied in ``recorded_at`` order (TC-GPS-002, TC-GPS-004). Trip GPS
tracks (``trip_location_points``) and the WebSocket stream come with live tracking.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.tracking.models import DriverLocation
from telalaki.modules.tracking.schemas import LocationPointIn

MAX_ACCURACY_M = 200  # [BASELINE] coarser fixes are not used for matching or geofences
PRESENCE = dt.timedelta(seconds=60)
CLOCK_SKEW = dt.timedelta(seconds=60)


def _point(lat: float, lng: float):  # type: ignore[no-untyped-def]
    return func.ST_GeogFromText(f"SRID=4326;POINT({lng!r} {lat!r})")


async def ingest(
    session: AsyncSession, driver_id: uuid.UUID, points: list[LocationPointIn], now: dt.datetime
) -> int:
    """Store the newest usable point; returns how many points were usable."""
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
        return 0
    latest = usable[-1]
    recorded_at = min(latest.recorded_at, now)
    values = {
        "driver_id": driver_id,
        "location": _point(latest.lat, latest.lng),
        "heading_deg": latest.heading_deg,
        "speed_mps": Decimal(str(latest.speed_mps)) if latest.speed_mps is not None else None,
        "accuracy_m": Decimal(str(latest.accuracy_m)) if latest.accuracy_m is not None else None,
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
    return len(usable)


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
