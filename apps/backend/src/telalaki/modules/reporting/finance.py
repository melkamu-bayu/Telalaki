"""Finance views under /v1/admin/finance (API-270/271/276, FR-ADM-FIN-01/03).

Payments list and detail, and cash reconciliation per driver: cash collected, commission
owed, digital earnings, cancellation fees, top-ups, payouts, adjustments, balance and
wallet state. Needs ``finance.view`` for all cities. Re-verifying a payment with the
provider (API-272) needs a payment provider, which is not configured.
"""

import datetime as dt
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from telalaki.core.deps import DbSession
from telalaki.core.errors import AppError
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.bookings.api import cash_collected
from telalaki.modules.identity.api import users_by_id
from telalaki.modules.ledger.api import (
    drivers_with_balance,
    wallet_flows,
    wallet_limits,
    wallet_state,
)
from telalaki.modules.payments.api import PaymentRow, payment_page, payment_row
from telalaki.modules.reporting.schemas import MoneyOut
from telalaki.modules.reporting.service import EAT

router = APIRouter(prefix="/v1/admin/finance", tags=["admin-finance"])
NO_STORE = {"Cache-Control": "no-store"}
MAX_DAYS = 366


async def _finance_view(
    principal: Annotated[AdminPrincipal, Depends(require("finance.view"))],
) -> AdminPrincipal:
    if principal.permissions.get("finance.view") is not None:
        raise AppError(
            403, "FORBIDDEN", "Forbidden", detail="Finance views need a grant for all cities."
        )
    return principal


View = Annotated[AdminPrincipal, Depends(_finance_view)]


class PaymentsOut(BaseModel):
    items: list[PaymentRow]
    total: int


class CashRowOut(BaseModel):
    driver_id: uuid.UUID
    full_name: str | None
    phone: str
    wallet_account_id: uuid.UUID | None
    cash_trips: int
    cash_collected: MoneyOut
    # Wallet movements in the period, from the driver's side (positive = credited).
    commission_on_cash_trips: MoneyOut  # owed to Telalaki (negative)
    digital_earnings: MoneyOut
    cancellation_fees: MoneyOut
    top_ups: MoneyOut
    payouts: MoneyOut  # net of reversals
    adjustments: MoneyOut
    balance: MoneyOut  # now; positive = Telalaki owes the driver
    wallet_state: str  # OK | WARNING | BLOCKED
    last_settlement_at: dt.datetime | None


class CashReconciliationOut(BaseModel):
    start: dt.datetime
    end: dt.datetime
    items: list[CashRowOut]
    total: int


@router.get("/payments")
async def list_payments(
    principal: View,
    session: DbSession,
    response: Response,
    method: Annotated[str | None, Query(pattern=r"^[A-Z_]{3,20}$")] = None,
    status: Annotated[str | None, Query(pattern=r"^[A-Z_]{3,20}$")] = None,
    purpose: Annotated[str | None, Query(pattern=r"^[A-Z_]{3,30}$")] = None,
    trip_id: uuid.UUID | None = None,
    created_from: dt.datetime | None = None,
    created_to: dt.datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> PaymentsOut:
    """API-270 (FR-ADM-FIN-01). Payouts are listed with their batches."""
    response.headers.update(NO_STORE)
    rows, total = await payment_page(
        session, method=method, status=status, purpose=purpose, trip_id=trip_id,
        created_from=created_from, created_to=created_to, limit=limit, offset=offset,
    )  # fmt: skip
    return PaymentsOut(items=rows, total=total)


@router.get("/payments/{payment_id}")
async def payment_detail(
    payment_id: uuid.UUID, principal: View, session: DbSession, response: Response
) -> PaymentRow:
    """API-271."""
    response.headers.update(NO_STORE)
    row = await payment_row(session, payment_id)
    if row is None:
        raise AppError(404, "NOT_FOUND", "Not found")
    return row


def _sum(by_type: dict[str, int], *types: str) -> MoneyOut:
    return MoneyOut(amount=sum(by_type.get(t, 0) for t in types))


@router.get("/cash-reconciliation")
async def cash_reconciliation(
    principal: View,
    session: DbSession,
    response: Response,
    from_: Annotated[dt.date | None, Query(alias="from")] = None,
    to: dt.date | None = None,
    state: Literal["OK", "WARNING", "BLOCKED"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> CashReconciliationOut:
    """API-276 (FR-ADM-FIN-03): drivers with cash trips in the period or a non-zero wallet,
    most owed to Telalaki first. Days are Ethiopian time; the default is the last 7 days."""
    response.headers.update(NO_STORE)
    today = dt.datetime.now(dt.UTC).astimezone(EAT).date()
    end_day = to or today
    start_day = from_ or end_day - dt.timedelta(days=6)
    if start_day > end_day or (end_day - start_day).days + 1 > MAX_DAYS:
        raise AppError(422, "VALIDATION_ERROR", "Validation error", detail="Check from/to.")
    start = dt.datetime.combine(start_day, dt.time(), EAT)
    end = dt.datetime.combine(end_day + dt.timedelta(days=1), dt.time(), EAT)
    cash = await cash_collected(session, None, start, end)
    ids = list(set(cash) | set(await drivers_with_balance(session)))
    flows = await wallet_flows(session, ids, start, end)
    limits = await wallet_limits(session)
    users = await users_by_id(session, ids)
    rows: list[CashRowOut] = []
    for driver_id in ids:
        f = flows.get(driver_id)
        by_type: dict[str, Any] = f.by_type if f else {}
        balance = f.balance_santim if f else 0
        c = cash.get(driver_id)
        u = users.get(driver_id)
        rows.append(
            CashRowOut(
                driver_id=driver_id, full_name=u.full_name if u else None,
                phone=u.phone_e164 if u else "",
                wallet_account_id=f.wallet_account_id if f else None,
                cash_trips=c.trips if c else 0,
                cash_collected=MoneyOut(amount=c.collected_santim if c else 0),
                commission_on_cash_trips=_sum(by_type, "TRIP_CASH_SETTLEMENT"),
                digital_earnings=_sum(by_type, "TRIP_DIGITAL_SETTLEMENT"),
                cancellation_fees=_sum(by_type, "CANCELLATION_FEE"),
                top_ups=_sum(by_type, "DRIVER_TOPUP"),
                payouts=_sum(by_type, "PAYOUT", "PAYOUT_REVERSAL"),
                adjustments=_sum(by_type, "MANUAL_ADJUSTMENT"),
                balance=MoneyOut(amount=balance),
                wallet_state=wallet_state(balance, limits),
                last_settlement_at=f.last_settlement_at if f else None,
            )
        )  # fmt: skip
    if state is not None:
        rows = [r for r in rows if r.wallet_state == state]
    rows.sort(key=lambda r: (r.balance.amount, str(r.driver_id)))
    return CashReconciliationOut(
        start=start, end=end, items=rows[offset : offset + limit], total=len(rows)
    )
