"""Cancelling a booking (FR-CUS-15/19, FR-DRV-13, DOC-15 §14, DOC-16 §7).

The customer may cancel until the goods are picked up. While searching it is free; after
assignment the DOC-16 §7 fee applies (see ``pricing.cancellation``). A fee is owed by the
customer (``CUSTOMER_RECEIVABLE``) and shared with the driver at the trip's commission rate:

    Dr CUSTOMER_RECEIVABLE C;  Cr DRIVER_WALLET C - Kc;  Cr PLATFORM_REVENUE Kc

An unpaid fee is added to the customer's next cash trip and shown there; a digital booking
is refused until it is paid (digital payment is not available yet).
"""

import datetime as dt
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.bookings.models import Trip
from telalaki.modules.catalog.api import setting_value
from telalaki.modules.ledger.api import Account, customer_receivable, driver_wallet, post
from telalaki.modules.pricing.api import (
    AFTER_ARRIVAL,
    AFTER_GRACE,
    Fee,
    cancellation_fee,
    grace_seconds,
)

CUSTOMER_CANCELLABLE = ("SEARCHING", "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING")
FREE, WITHIN_GRACE, NOT_ALLOWED = "FREE", "WITHIN_GRACE", "NOT_ALLOWED"
NO_FEE = Fee(0, 0)


@dataclass(frozen=True)
class Assessment:
    allowed: bool
    scenario: (
        str  # FREE | WITHIN_GRACE | CUSTOMER_AFTER_GRACE | CUSTOMER_AFTER_ARRIVAL | NOT_ALLOWED
    )
    fee: Fee
    waived: bool = False  # the driver was more than the allowed time late
    free_until: dt.datetime | None = None  # end of the grace period


async def int_setting(session: AsyncSession, key: str) -> int:
    value = await setting_value(session, key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise LookupError(f"setting {key} must be an integer")
    return value


async def assess(session: AsyncSession, trip: Trip, now: dt.datetime) -> Assessment:
    """What cancelling now would cost the customer."""
    if trip.status not in CUSTOMER_CANCELLABLE:
        return Assessment(False, NOT_ALLOWED, NO_FEE)
    if trip.status == "SEARCHING" or trip.driver_id is None:
        return Assessment(True, FREE, NO_FEE)
    if trip.status == "DRIVER_ASSIGNED":
        assigned = trip.assigned_at or now
        grace = await grace_seconds(session, trip.city_id, trip.vehicle_category_id, now)
        free_until = assigned + dt.timedelta(seconds=grace)
        if now <= free_until:
            return Assessment(True, WITHIN_GRACE, NO_FEE, free_until=free_until)
        if trip.pickup_eta_at is not None:
            late = await int_setting(session, "trip.late_driver_waiver_s")
            if now > trip.pickup_eta_at + dt.timedelta(seconds=late):
                return Assessment(True, AFTER_GRACE, NO_FEE, waived=True)
        scenario = AFTER_GRACE
    else:
        scenario = AFTER_ARRIVAL
    fee = await cancellation_fee(
        session,
        city_id=trip.city_id,
        vehicle_category_id=trip.vehicle_category_id,
        quote_id=trip.quote_id,
        scenario=scenario,
        at=now,
    )
    return Assessment(True, scenario, fee)


async def charge_fee(session: AsyncSession, trip: Trip, fee: Fee, scenario: str) -> None:
    """Record the fee on the trip and post it (the caller commits)."""
    trip.cancellation_fee_santim = fee.amount
    if fee.amount == 0 or trip.driver_id is None:
        return
    await post(
        session,
        tx_type="CANCELLATION_FEE",
        description=f"Cancellation fee for {trip.reference} ({scenario})",
        lines=[
            (customer_receivable(trip.customer_id), fee.amount),
            (driver_wallet(trip.driver_id), -(fee.amount - fee.commission)),
            (Account("PLATFORM_REVENUE"), -fee.commission),
        ],
        idempotency_key=f"cancel-fee:{trip.id}",
        trip_id=trip.id,
    )
