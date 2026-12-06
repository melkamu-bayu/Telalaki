"""Driver availability (API-072, FR-DRV-05/06) and the driver side of the dispatch filter
(DOC-15 §6 rules 1-3).

A driver may go online only when ACTIVE, with an approved active vehicle and no expired
mandatory document. The wallet rule (balance above the blocking limit) needs the ledger,
which does not exist yet: no driver has a balance, so nobody is blocked by it today, and the
check is added with the ledger.
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.drivers.models import Driver, DriverDocument
from telalaki.modules.fleet.api import dispatch_vehicles
from telalaki.modules.ledger.api import wallet_blocked


@dataclass(frozen=True)
class AvailableDriver:
    driver_id: uuid.UUID
    vehicle_id: uuid.UUID
    rating: float | None
    acceptance_rate: float | None


def _usable(today: dt.date):  # type: ignore[no-untyped-def]
    """SQL conditions every driver who goes online or gets offers must meet."""
    return (
        Driver.status == "ACTIVE",
        Driver.active_vehicle_id.is_not(None),
        or_(Driver.licence_expiry.is_(None), Driver.licence_expiry >= today),
        ~select(DriverDocument.id)
        .where(
            DriverDocument.driver_id == Driver.user_id,
            DriverDocument.status.in_(("APPROVED", "EXPIRED")),
            DriverDocument.expires_on < today,
        )
        .exists(),
    )


async def ineligibility(session: AsyncSession, driver_id: uuid.UUID, today: dt.date) -> list[str]:
    """Why the driver cannot go online (empty when they can)."""
    driver = await session.get(Driver, driver_id)
    if driver is None:
        return ["PROFILE_REQUIRED"]
    reasons = []
    if driver.status != "ACTIVE":
        reasons.append("DRIVER_NOT_ACTIVE")
    expired_document = await session.scalar(
        select(DriverDocument.id)
        .where(
            DriverDocument.driver_id == driver_id,
            DriverDocument.status.in_(("APPROVED", "EXPIRED")),
            DriverDocument.expires_on < today,
        )
        .limit(1)
    )
    licence_expired = driver.licence_expiry is not None and driver.licence_expiry < today
    if expired_document is not None or licence_expired:
        reasons.append("DRIVER_DOCUMENT_EXPIRED")
    if driver.active_vehicle_id is None:
        reasons.append("NO_ACTIVE_VEHICLE")
    else:
        vehicle = (await dispatch_vehicles(session, [driver.active_vehicle_id], today))[
            driver.active_vehicle_id
        ]
        if not vehicle.approved:
            reasons.append("VEHICLE_NOT_APPROVED")
        if vehicle.has_expired_document:
            reasons.append("VEHICLE_DOCUMENT_EXPIRED")
    if await wallet_blocked(session, driver_id):
        reasons.append("WALLET_BLOCKED")  # balance at or below the blocking limit (D-07)
    return reasons


async def set_online(session: AsyncSession, driver_id: uuid.UUID, online: bool) -> None:
    driver = await session.get(Driver, driver_id, with_for_update=True)
    if driver is None:  # pragma: no cover - checked by ineligibility() first
        raise LookupError("no driver profile")
    driver.is_online = online


async def available_drivers(
    session: AsyncSession, driver_ids: list[uuid.UUID], today: dt.date
) -> list[AvailableDriver]:
    """Of ``driver_ids``: online, eligible and not on a trip (DOC-15 §6 rules 1 and 3)."""
    if not driver_ids:
        return []
    rows = await session.execute(
        select(
            Driver.user_id, Driver.active_vehicle_id, Driver.rating_avg, Driver.acceptance_rate
        ).where(
            Driver.user_id.in_(driver_ids),
            Driver.is_online,
            Driver.current_trip_id.is_(None),
            *_usable(today),
        )
    )
    return [
        AvailableDriver(
            driver_id=d,
            vehicle_id=v,
            rating=float(r) if r is not None else None,
            acceptance_rate=float(a) if a is not None else None,
        )
        for d, v, r, a in rows.all()
        if v is not None
    ]


async def claim_for_trip(session: AsyncSession, driver_id: uuid.UUID, trip_id: uuid.UUID) -> bool:
    """Mark the driver busy with ``trip_id``; False when they are already on a trip or can no
    longer take one."""
    driver = await session.get(Driver, driver_id, with_for_update=True)
    if driver is None or driver.current_trip_id is not None or driver.status != "ACTIVE":
        return False
    driver.current_trip_id = trip_id
    return True


async def release_from_trip(
    session: AsyncSession, driver_id: uuid.UUID, trip_id: uuid.UUID
) -> None:
    driver = await session.get(Driver, driver_id, with_for_update=True)
    if driver is not None and driver.current_trip_id == trip_id:
        driver.current_trip_id = None


async def take_offline(session: AsyncSession, driver_id: uuid.UUID) -> None:
    """After too many missed offers (dispatch.missed_offers_auto_offline)."""
    driver = await session.get(Driver, driver_id, with_for_update=True)
    if driver is not None:
        driver.is_online = False


async def current_trip_of(session: AsyncSession, driver_id: uuid.UUID) -> uuid.UUID | None:
    return await session.scalar(select(Driver.current_trip_id).where(Driver.user_id == driver_id))


async def active_vehicle_of(session: AsyncSession, driver_id: uuid.UUID) -> uuid.UUID | None:
    return await session.scalar(select(Driver.active_vehicle_id).where(Driver.user_id == driver_id))
