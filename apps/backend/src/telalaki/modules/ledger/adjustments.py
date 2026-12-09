"""Manual ledger adjustments with maker-checker (API-278/279, FR-ADM-FIN-03, DOC-16 §9).

A finance officer proposes; a different admin approves (then it is posted) or rejects.
Postings use the ADJUSTMENT account as the other side:

    in the user's favour A > 0:  Cr DRIVER_WALLET / CUSTOMER_RECEIVABLE A;  Dr ADJUSTMENT A
    against the user A < 0:      the reverse

The caller checks that the owner is a driver (wallet) or customer (receivable).
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.ledger.payout_models import LedgerAdjustment
from telalaki.modules.ledger.service import Account, post

MAX_ABS_SANTIM = 100_000_000  # 1,000,000 ETB: a typo guard, not a business limit


@dataclass(frozen=True)
class Proposal:
    account_type: str  # DRIVER_WALLET | CUSTOMER_RECEIVABLE
    owner_user_id: uuid.UUID
    amount_santim: int
    reason: str
    trip_id: uuid.UUID | None
    ticket_id: uuid.UUID | None


async def propose(session: AsyncSession, admin_id: uuid.UUID, p: Proposal) -> LedgerAdjustment:
    if p.amount_santim == 0 or abs(p.amount_santim) > MAX_ABS_SANTIM:
        raise AppError(422, "VALIDATION_ERROR", "Validation error", detail="Amount out of range.")
    adjustment = LedgerAdjustment(
        id=uuid.uuid4(),
        account_type=p.account_type,
        owner_user_id=p.owner_user_id,
        amount_santim=p.amount_santim,
        reason=p.reason,
        trip_id=p.trip_id,
        ticket_id=p.ticket_id,
        requested_by=admin_id,
    )
    session.add(adjustment)
    await session.flush()
    return adjustment


async def _proposed(
    session: AsyncSession, adjustment_id: uuid.UUID, admin_id: uuid.UUID
) -> LedgerAdjustment:
    adjustment = await session.scalar(
        select(LedgerAdjustment).where(LedgerAdjustment.id == adjustment_id).with_for_update()
    )
    if adjustment is None:
        raise AppError(404, "NOT_FOUND", "Not found")
    if adjustment.status != "PROPOSED":
        raise AppError(
            409, "INVALID_STATE_TRANSITION", "This is not possible at this stage",
            detail=f"The adjustment is {adjustment.status.lower()}.",
        )  # fmt: skip
    if adjustment.requested_by == admin_id:
        raise AppError(403, "MAKER_CHECKER", "Another admin must decide", detail="You proposed it.")
    return adjustment


async def decide(
    session: AsyncSession,
    adjustment_id: uuid.UUID,
    *,
    admin_id: uuid.UUID,
    approve: bool,
    note: str | None,
    now: dt.datetime,
) -> LedgerAdjustment:
    """API-279 (the caller audits and commits)."""
    adjustment = await _proposed(session, adjustment_id, admin_id)
    adjustment.decided_by, adjustment.decided_at, adjustment.decision_note = admin_id, now, note
    if not approve:
        adjustment.status = "REJECTED"
        await session.flush()
        return adjustment
    amount = adjustment.amount_santim
    posted = await post(
        session,
        tx_type="MANUAL_ADJUSTMENT",
        description=f"Adjustment: {adjustment.reason}"[:200],
        lines=[
            (Account(adjustment.account_type, adjustment.owner_user_id), -amount),
            (Account("ADJUSTMENT"), amount),
        ],
        idempotency_key=f"adjustment:{adjustment.id}",
        trip_id=adjustment.trip_id,
        created_by_admin=adjustment.requested_by,
        approved_by_admin=admin_id,
    )
    adjustment.status, adjustment.transaction_id = "APPROVED", posted.transaction_id
    await session.flush()
    return adjustment


async def adjustments(
    session: AsyncSession, status: str | None, limit: int, offset: int
) -> tuple[list[LedgerAdjustment], int]:
    query = select(LedgerAdjustment)
    if status is not None:
        query = query.where(LedgerAdjustment.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(LedgerAdjustment.created_at.desc(), LedgerAdjustment.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total
