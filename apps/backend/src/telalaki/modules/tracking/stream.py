"""Recording driver positions and streaming them to the trip's subscribers (FR-SYS-03)."""

import datetime as dt
import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import pubsub
from telalaki.modules.bookings.api import trip_parties
from telalaki.modules.tracking.live import LivePosition, live_position
from telalaki.modules.tracking.schemas import LocationPointIn
from telalaki.modules.tracking.service import Ingested, ingest


async def current_position(
    session: AsyncSession, trip_id: uuid.UUID, now: dt.datetime
) -> LivePosition | None:
    trip = await trip_parties(session, trip_id)
    return await live_position(session, trip, now) if trip else None


async def record_locations(
    session: AsyncSession,
    redis: Redis | None,
    driver_id: uuid.UUID,
    points: list[LocationPointIn],
    now: dt.datetime,
) -> Ingested:
    """Ingest, commit, then publish ``trip.location`` (DOC-10 §11) when on a trip."""
    result = await ingest(session, driver_id, points, now)
    await session.commit()
    if result.trip_id is not None:
        position = await current_position(session, result.trip_id, now)
        if position is not None:
            await pubsub.publish(
                redis, f"trip:{result.trip_id}", "trip.location", position.as_event()
            )
    return result
