"""Who a trip concerns, for notifications (FR-SYS-06)."""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.bookings.models import Trip
from telalaki.modules.fleet.api import vehicle_card
from telalaki.modules.identity.api import users_by_id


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


async def trip_parties(session: AsyncSession, trip_id: uuid.UUID) -> TripParties | None:
    trip = await session.get(Trip, trip_id)
    if trip is None:
        return None
    name = ""
    if trip.driver_id is not None:
        user = (await users_by_id(session, [trip.driver_id])).get(trip.driver_id)
        name = (user.full_name or "") if user else ""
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
    )
