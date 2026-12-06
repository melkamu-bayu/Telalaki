"""Who a trip concerns and where it goes, for notifications and tracking (FR-SYS-06,
FR-CUS-18/29/30)."""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.bookings.codes import TripSecrets
from telalaki.modules.bookings.models import Trip, TripStatusHistory, TripStop
from telalaki.modules.fleet.api import vehicle_card
from telalaki.modules.identity.api import users_by_id

TERMINAL_STATUSES = ("COMPLETED", "CANCELLED", "NO_DRIVER_FOUND", "RETURNED")


@dataclass(frozen=True)
class TripParties:
    id: uuid.UUID
    reference: str
    customer_id: uuid.UUID
    driver_id: uuid.UUID | None
    driver_name: str
    plate: str
    final_total_santim: int | None
    city_id: uuid.UUID
    status: str
    delivered_at: dt.datetime | None
    receiver_phone: str = ""
    language_code: str = "am"  # the customer's; used for the receiver's SMS
    vehicle_category_id: uuid.UUID | None = None


async def trip_parties(session: AsyncSession, trip_id: uuid.UUID) -> TripParties | None:
    trip = await session.get(Trip, trip_id)
    if trip is None:
        return None
    ids = [trip.customer_id] + ([trip.driver_id] if trip.driver_id else [])
    users = await users_by_id(session, ids)
    name = ""
    if trip.driver_id is not None:
        user = users.get(trip.driver_id)
        name = (user.full_name or "") if user else ""
    customer = users.get(trip.customer_id)
    card = await vehicle_card(session, trip.vehicle_id) if trip.vehicle_id else None
    return TripParties(
        id=trip.id,
        reference=trip.reference,
        customer_id=trip.customer_id,
        driver_id=trip.driver_id,
        driver_name=name,
        plate=card.plate if card else "",
        final_total_santim=trip.final_total_santim,
        city_id=trip.city_id,
        status=trip.status,
        delivered_at=trip.delivered_at,
        receiver_phone=trip.receiver_phone,
        language_code=customer.language_code if customer else "am",
        vehicle_category_id=trip.vehicle_category_id,
    )


async def stop_points(session: AsyncSession, trip_id: uuid.UUID) -> dict[str, tuple[float, float]]:
    """``{"PICKUP": (lat, lng), "DROPOFF": (lat, lng)}``."""
    rows = await session.execute(
        select(
            TripStop.stop_type,
            func.ST_Y(func.geometry(TripStop.location)),
            func.ST_X(func.geometry(TripStop.location)),
        ).where(TripStop.trip_id == trip_id)
    )
    return {kind: (lat, lng) for kind, lat, lng in rows.all()}


async def trip_id_for_tracking_token(session: AsyncSession, token_hash: str) -> uuid.UUID | None:
    return await session.scalar(select(Trip.id).where(Trip.tracking_token_hash == token_hash))


async def became_terminal_at(session: AsyncSession, trip_id: uuid.UUID) -> dt.datetime | None:
    """When a trip in a terminal status got there (public links expire 1 h later)."""
    return await session.scalar(
        select(func.max(TripStatusHistory.created_at)).where(
            TripStatusHistory.trip_id == trip_id,
            TripStatusHistory.to_status.in_(TERMINAL_STATUSES),
        )
    )


async def delivery_code_of(session: AsyncSession, secrets: TripSecrets, trip_id: uuid.UUID) -> str:
    encrypted = await session.scalar(select(Trip.delivery_code_encrypted).where(Trip.id == trip_id))
    if encrypted is None:
        raise LookupError(f"trip {trip_id} not found")
    return secrets.reveal_delivery_code(trip_id, encrypted)
