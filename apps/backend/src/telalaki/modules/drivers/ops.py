"""Driver figures for operations staff (dashboard, alerts, live map; DOC-13 §4/§8)."""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.drivers.models import Driver, DriverDocument

Cities = frozenset[uuid.UUID] | None


@dataclass(frozen=True)
class DriverCounts:
    by_status: dict[str, int]
    online: int


async def driver_counts(session: AsyncSession, cities: Cities) -> DriverCounts:
    scope = [Driver.city_id.in_(cities)] if cities is not None else []
    rows = await session.execute(
        select(Driver.status, func.count()).where(*scope).group_by(Driver.status)
    )
    online = await session.scalar(
        select(func.count()).select_from(Driver).where(Driver.is_online.is_(True), *scope)
    )
    return DriverCounts(dict(rows.all()), online or 0)


@dataclass(frozen=True)
class OnlineDriver:
    driver_id: uuid.UUID
    city_id: uuid.UUID
    vehicle_id: uuid.UUID | None
    current_trip_id: uuid.UUID | None


async def online_drivers(session: AsyncSession, cities: Cities) -> list[OnlineDriver]:
    query = select(
        Driver.user_id, Driver.city_id, Driver.active_vehicle_id, Driver.current_trip_id
    ).where(Driver.is_online.is_(True))
    if cities is not None:
        query = query.where(Driver.city_id.in_(cities))
    return [OnlineDriver(*row) for row in (await session.execute(query)).all()]


@dataclass(frozen=True)
class ExpiringDocument:
    driver_id: uuid.UUID
    document_id: uuid.UUID
    doc_type: str
    expires_on: dt.date


async def expiring_documents(
    session: AsyncSession, cities: Cities, today: dt.date, days: int
) -> list[ExpiringDocument]:
    """Approved documents of active drivers that expire within ``days`` (alerts)."""
    query = (
        select(DriverDocument.driver_id, DriverDocument.id, DriverDocument.doc_type,
               DriverDocument.expires_on)
        .join(Driver, Driver.user_id == DriverDocument.driver_id)
        .where(
            DriverDocument.status == "APPROVED",
            DriverDocument.expires_on >= today,
            DriverDocument.expires_on <= today + dt.timedelta(days=days),
            Driver.status == "ACTIVE",
        )
        .order_by(DriverDocument.expires_on)
    )  # fmt: skip
    if cities is not None:
        query = query.where(Driver.city_id.in_(cities))
    return [
        ExpiringDocument(driver, doc, kind, expires)
        for driver, doc, kind, expires in (await session.execute(query)).all()
        if expires is not None
    ]
