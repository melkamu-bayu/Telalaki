"""Latest driver positions for operations staff (live map, GPS-lost alerts)."""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.tracking.models import DriverLocation


@dataclass(frozen=True)
class Fix:
    lat: float
    lng: float
    heading_deg: int | None
    recorded_at: dt.datetime


async def last_fixes(session: AsyncSession, driver_ids: list[uuid.UUID]) -> dict[uuid.UUID, Fix]:
    if not driver_ids:
        return {}
    rows = await session.execute(
        select(
            DriverLocation.driver_id,
            func.ST_Y(func.geometry(DriverLocation.location)),
            func.ST_X(func.geometry(DriverLocation.location)),
            DriverLocation.heading_deg,
            DriverLocation.recorded_at,
        ).where(DriverLocation.driver_id.in_(driver_ids))
    )
    return {d: Fix(lat, lng, h, at) for d, lat, lng, h, at in rows.all()}
