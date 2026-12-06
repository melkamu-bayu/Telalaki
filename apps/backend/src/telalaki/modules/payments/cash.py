"""Cash collection (DOC-16 §8.3, §9, §11; FR-DRV-15).

When the driver confirms the full amount ``T`` (plus any earlier unpaid cancellation fee
``B`` carried onto this trip, DOC-16 §7) the trip is paid and completed in one
transaction: a ``CASH`` payment is recorded, the ledger posts the cash settlement
(Dr DRIVER_WALLET ``T - E``, Dr PROMO_EXPENSE ``P``, Cr PLATFORM_REVENUE ``K + S + rounding``)
and the trip moves to ``COMPLETED``. The driver kept the cash, so their wallet goes down by
what they owe Telalaki.

A different amount is not settled: it is recorded for support (``trip.cash_mismatch``
outbox event and a HIGH payment ticket) and the trip stays delivered and unpaid until
support resolves it or the driver confirms the full amount.
"""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import idempotency
from telalaki.core.errors import AppError
from telalaki.core.outbox import OutboxEvent
from telalaki.modules.bookings.api import (
    Actor,
    FinalFigures,
    TripSecrets,
    complete_paid_trip,
    driver_trip_view,
    lock_driver_trip,
    trip_parties,
)
from telalaki.modules.ledger.api import (
    Account,
    customer_receivable,
    driver_wallet,
    post,
    wallet_balance,
    wallet_limits,
    wallet_state,
)
from telalaki.modules.payments.models import Payment
from telalaki.modules.payments.schemas import CashConfirmationIn, CashMismatchOut, MoneyOut
from telalaki.modules.pricing.api import settlement_for_quote
from telalaki.modules.support.api import open_ticket

ENDPOINT = "/v1/driver/trips/{id}/cash-confirmation"


def not_cash() -> AppError:
    return AppError(409, "NOT_A_CASH_TRIP", "This trip is paid digitally")


def not_due() -> AppError:
    return AppError(
        409,
        "INVALID_STATE_TRANSITION",
        "This is not possible at this stage",
        detail="Cash is confirmed once, after delivery.",
    )


def note_required() -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": "note", "code": "required", "message": "Say why the amount differs."}],
    )


async def confirm_cash(
    session: AsyncSession,
    secrets: TripSecrets,
    driver_id: uuid.UUID,
    trip_id: uuid.UUID,
    body: CashConfirmationIn,
    key: str,
    now: dt.datetime,
) -> tuple[int, dict[str, Any]]:
    endpoint = ENDPOINT.replace("{id}", str(trip_id))
    replay = await idempotency.claim(
        session,
        user_id=driver_id,
        endpoint=endpoint,
        key=key,
        body_hash=idempotency.request_hash(body.model_dump(mode="json")),
    )
    if replay is not None:
        await session.rollback()
        return replay.status, replay.body

    trip = await lock_driver_trip(session, trip_id, driver_id)
    if trip.payment_method != "CASH":
        raise not_cash()
    if trip.status != "DELIVERED" or trip.payment_status != "PENDING":
        raise not_due()

    prior = trip.prior_balance_santim
    expected = trip.quoted_total_santim + prior
    if body.amount.amount != expected:
        if body.note is None:
            raise note_required()
        session.add(
            OutboxEvent(
                aggregate_type="trip",
                aggregate_id=trip.id,
                event_type="trip.cash_mismatch",
                payload={
                    "driver_id": str(driver_id),
                    "expected_santim": expected,
                    "reported_santim": body.amount.amount,
                    "note": body.note,
                },
            )
        )
        parties = await trip_parties(session, trip.id)
        await open_ticket(
            session,
            requester_id=driver_id,
            requester_role="DRIVER",
            ticket_type="PAYMENT",
            subject=f"Cash amount differs on {trip.reference}",
            body=(
                f"Expected ETB {expected / 100:,.2f}, driver received ETB "
                f"{body.amount.amount / 100:,.2f}. Driver's note: {body.note}"
            ),
            now=now,
            trip=parties,
            category="cash_mismatch",
            priority="HIGH",
            author_type="SYSTEM",
        )
        out = CashMismatchOut(
            expected=MoneyOut(amount=expected), reported=MoneyOut(amount=body.amount.amount)
        ).model_dump(mode="json")
        await idempotency.store(
            session, user_id=driver_id, endpoint=endpoint, key=key, status=202, body=out
        )
        await session.commit()
        return 202, out

    s = await settlement_for_quote(session, trip.quote_id)
    if s.total != trip.quoted_total_santim:  # pragma: no cover - the trip's total is the quote's
        raise RuntimeError(f"trip {trip.id} total differs from its quote")
    payment = Payment(
        purpose="TRIP",
        trip_id=trip.id,
        payer_user_id=trip.customer_id,
        method="CASH",
        amount_santim=expected,
        status="SUCCEEDED",
        succeeded_at=now,
        idempotency_key=f"trip-cash:{trip.id}",
    )
    session.add(payment)
    await session.flush()
    limits = await wallet_limits(session)
    state_before = wallet_state(await wallet_balance(session, driver_id), limits)
    await post(
        session,
        tx_type="TRIP_CASH_SETTLEMENT",
        description=f"Cash trip {trip.reference}: commission and fees owed",
        lines=[
            (driver_wallet(driver_id), expected - s.driver_earning),
            (Account("PROMO_EXPENSE"), s.discount),
            (Account("PLATFORM_REVENUE"), -s.platform_revenue),
            (customer_receivable(trip.customer_id), -prior),
        ],
        idempotency_key=f"trip-cash:{trip.id}",
        trip_id=trip.id,
        payment_id=payment.id,
    )
    balance = await wallet_balance(session, driver_id)
    state_after = wallet_state(balance, limits)
    if state_after != state_before and state_after in ("WARNING", "BLOCKED"):
        # DOC-12 §9: the driver is told when the wallet crosses a limit.
        session.add(
            OutboxEvent(
                aggregate_type="driver",
                aggregate_id=driver_id,
                event_type="wallet.blocked" if state_after == "BLOCKED" else "wallet.below_warning",
                payload={"owed_santim": -balance},
            )
        )
    await complete_paid_trip(
        session,
        trip.id,
        FinalFigures(
            fare=s.fare,
            total=s.total,
            commission=s.commission,
            driver_earning=s.driver_earning,
            discount=s.discount,
        ),
        Actor("DRIVER", driver_id),
        now=now,
        idempotency_key=key,
        event_payload={"payment_method": "CASH", "amount_santim": s.total},
    )
    await session.flush()
    out = (await driver_trip_view(session, secrets, trip.id, driver_id)).model_dump(mode="json")
    await idempotency.store(
        session, user_id=driver_id, endpoint=endpoint, key=key, status=200, body=out
    )
    await session.commit()
    return 200, out
