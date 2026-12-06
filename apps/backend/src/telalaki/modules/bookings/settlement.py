"""Closing a delivered trip once it is paid (DOC-15 §3: DELIVERED → COMPLETED when the
payment is PAID; DOC-16 §8). The payments module decides that the trip is paid; this module
records the final figures and moves the trip."""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.bookings import errors
from telalaki.modules.bookings.models import Trip
from telalaki.modules.bookings.state import Actor, transition


@dataclass(frozen=True)
class TripToSettle:
    id: uuid.UUID
    reference: str
    customer_id: uuid.UUID
    quote_id: uuid.UUID
    status: str
    payment_method: str
    payment_status: str
    quoted_total_santim: int
    prior_balance_santim: int = 0  # an earlier unpaid fee collected with this trip


@dataclass(frozen=True)
class FinalFigures:
    fare: int
    total: int
    commission: int
    driver_earning: int
    discount: int


def settlement_needs_support() -> AppError:
    return AppError(
        409,
        "SUPPORT_REQUIRED",
        "Support must settle this trip",
        detail="The fare changed after booking; support confirms the amount.",
    )


async def lock_driver_trip(
    session: AsyncSession, trip_id: uuid.UUID, driver_id: uuid.UUID
) -> TripToSettle:
    """The driver's trip, locked for settlement; other drivers get 404."""
    trip = await session.scalar(
        select(Trip).where(Trip.id == trip_id, Trip.driver_id == driver_id).with_for_update()
    )
    if trip is None:
        raise errors.not_found()
    if trip.waiting_fee_santim or trip.adjustment_santim:
        # Waiting fees and fare adjustments are not built yet; never settle a changed fare
        # on the quote's figures.
        raise settlement_needs_support()
    return TripToSettle(
        id=trip.id,
        reference=trip.reference,
        customer_id=trip.customer_id,
        quote_id=trip.quote_id,
        status=trip.status,
        payment_method=trip.payment_method,
        payment_status=trip.payment_status,
        quoted_total_santim=trip.quoted_total_santim,
        prior_balance_santim=trip.prior_balance_santim,
    )


async def complete_paid_trip(
    session: AsyncSession,
    trip_id: uuid.UUID,
    figures: FinalFigures,
    actor: Actor,
    *,
    now: dt.datetime,
    idempotency_key: str,
    event_payload: dict[str, object],
) -> None:
    """Record the final figures, mark the payment PAID and complete the trip (locked by
    :func:`lock_driver_trip` in this transaction)."""
    trip = await session.get(Trip, trip_id)
    if trip is None:  # pragma: no cover - locked by the caller
        raise RuntimeError("trip vanished")
    trip.final_fare_santim = figures.fare
    trip.final_total_santim = figures.total
    trip.commission_santim = figures.commission
    trip.driver_earning_santim = figures.driver_earning
    trip.discount_santim = figures.discount
    trip.payment_status = "PAID"
    await transition(
        session,
        trip,
        "COMPLETED",
        actor,
        now=now,
        idempotency_key=idempotency_key,
        event_payload=dict(event_payload),
    )
