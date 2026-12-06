"""Business and backlog gauges for Prometheus (DOC-20 §14), read from the database."""

from __future__ import annotations

import datetime as dt
from collections.abc import Awaitable, Callable, Mapping

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from telalaki.core.outbox import OutboxEvent
from telalaki.modules.bookings.models import ACTIVE_STATUSES, Trip
from telalaki.modules.drivers.models import Driver


def collector(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[], Awaitable[Mapping[str, float]]]:
    async def collect() -> Mapping[str, float]:
        async with session_factory() as session:
            active = await session.scalar(
                select(func.count()).select_from(Trip).where(Trip.status.in_(ACTIVE_STATUSES))
            )
            searching = await session.scalar(
                select(func.count()).select_from(Trip).where(Trip.status == "SEARCHING")
            )
            online = await session.scalar(
                select(func.count()).select_from(Driver).where(Driver.is_online.is_(True))
            )
            backlog, oldest = (
                await session.execute(
                    select(func.count(), func.min(OutboxEvent.created_at)).where(
                        OutboxEvent.processed_at.is_(None)
                    )
                )
            ).one()
        age = (dt.datetime.now(dt.UTC) - oldest).total_seconds() if oldest else 0.0
        return {
            "trips_active": float(active or 0),
            "trips_searching": float(searching or 0),
            "drivers_online": float(online or 0),
            "outbox_backlog": float(backlog or 0),
            "outbox_oldest_age_seconds": max(age, 0.0),
        }

    return collect
