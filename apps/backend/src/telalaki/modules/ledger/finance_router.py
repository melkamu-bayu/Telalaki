"""Finance: statements, adjustments and payout batches under /v1/admin/finance
(API-277…283, FR-ADM-FIN-03/04).

Money is not tied to one city, so these need grants for all cities. Executing a batch and
downloading its transfer file (full account numbers) also need a fresh MFA step-up. Every
change is audited.
"""

import datetime as dt
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import PlainTextResponse

from telalaki.core.deps import DbSession, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.admin.api import AdminPrincipal, require, require_step_up
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.identity.api import users_by_id
from telalaki.modules.ledger import adjustments, finance, payouts
from telalaki.modules.ledger.directory import FinanceDirectory, FinanceDirectoryDep
from telalaki.modules.ledger.payout_models import LedgerAdjustment, PayoutBatch
from telalaki.modules.ledger.payout_router import payout_out
from telalaki.modules.ledger.payout_schemas import (
    AdjustmentIn,
    AdjustmentOut,
    AdjustmentsOut,
    AdminPayoutOut,
    BatchCancelIn,
    BatchDetailOut,
    BatchesOut,
    BatchOut,
    DecisionIn,
    PayoutResultIn,
    StatementLineOut,
    StatementOut,
)
from telalaki.modules.ledger.payout_vault import PayoutVaultDep
from telalaki.modules.ledger.schemas import MoneyOut

router = APIRouter(prefix="/v1/admin/finance", tags=["admin-finance"])
NO_STORE = {"Cache-Control": "no-store"}


def _global(permission: str) -> Any:
    """``require(permission)`` with a grant that covers every city."""
    check = require(permission)

    async def dependency(principal: Annotated[AdminPrincipal, Depends(check)]) -> AdminPrincipal:
        if principal.permissions.get(permission) is not None:
            raise AppError(
                403, "FORBIDDEN", "Forbidden",
                detail="Finance actions need a grant for all cities.",
            )  # fmt: skip
        return principal

    return dependency


View = Annotated[AdminPrincipal, Depends(_global("finance.view"))]
Adjust = Annotated[AdminPrincipal, Depends(_global("finance.adjust"))]
Approve = Annotated[AdminPrincipal, Depends(_global("finance.approve"))]
Payouts = Annotated[AdminPrincipal, Depends(_global("finance.payouts"))]
StepUp = Annotated[AdminPrincipal, Depends(require_step_up)]


async def _audit(
    session: DbSession,
    principal: AdminPrincipal,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    request: Request,
    *,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> None:
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN", actor_id=principal.admin_id, action=action,
            entity_type=entity_type, entity_id=str(entity_id), after_state=after, reason=reason,
            ip_address=client_ip(request),
        ),
    )  # fmt: skip


# --------------------------------------------------------------------- statement
@router.get("/ledger/accounts/{account_id}/entries")
async def account_entries(
    account_id: uuid.UUID,
    principal: View,
    session: DbSession,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> StatementOut:
    """API-277: any ledger account's entries, newest first (ledger sign)."""
    response.headers.update(NO_STORE)
    info = await finance.account_info(session, account_id)
    if info is None:
        raise AppError(404, "NOT_FOUND", "Not found")
    lines, next_cursor = await finance.statement(session, account_id, cursor, limit)
    return StatementOut(
        account_id=info.id, account_type=info.account_type, owner_user_id=info.owner_user_id,
        balance=info.balance_santim,
        items=[
            StatementLineOut(
                entry_id=x.entry_id, transaction_id=x.transaction_id, created_at=x.created_at,
                type=x.tx_type, description=x.description, trip_id=x.trip_id,
                payout_id=x.payout_id, amount=x.amount_santim,
            )
            for x in lines
        ],
        next_cursor=next_cursor,
    )  # fmt: skip


# --------------------------------------------------------------------- adjustments
def _adjustment_out(a: LedgerAdjustment) -> AdjustmentOut:
    return AdjustmentOut(
        id=a.id, account_type=a.account_type, user_id=a.owner_user_id, amount=a.amount_santim,
        reason=a.reason, trip_id=a.trip_id, ticket_id=a.ticket_id, status=a.status,
        requested_by=a.requested_by, decided_by=a.decided_by, decided_at=a.decided_at,
        decision_note=a.decision_note, transaction_id=a.transaction_id, created_at=a.created_at,
    )  # fmt: skip


async def _check_owner(session: DbSession, directory: FinanceDirectory, body: AdjustmentIn) -> None:
    ok = (
        await directory.is_driver(session, body.user_id)
        if body.account_type == "DRIVER_WALLET"
        else await directory.is_customer(session, body.user_id)
    )
    if not ok:
        raise AppError(
            422, "VALIDATION_ERROR", "Validation error",
            errors=[{"field": "user_id", "code": "not_found",
                     "message": "No such driver or customer for this account."}],
        )  # fmt: skip


@router.post("/adjustments", status_code=201)
async def propose_adjustment(
    body: AdjustmentIn,
    principal: Adjust,
    session: DbSession,
    directory: FinanceDirectoryDep,
    request: Request,
) -> AdjustmentOut:
    """API-278 (maker). Posted only when a different admin approves."""
    await _check_owner(session, directory, body)
    adjustment = await adjustments.propose(
        session,
        principal.admin_id,
        adjustments.Proposal(
            body.account_type,
            body.user_id,
            body.amount,
            body.reason,
            body.trip_id,
            body.ticket_id,
        ),
    )
    await _audit(
        session, principal, "adjustment.propose", "ledger_adjustment", adjustment.id, request,
        after={"account_type": body.account_type, "user_id": str(body.user_id),
               "amount_santim": body.amount},
        reason=body.reason,
    )  # fmt: skip
    await session.commit()
    return _adjustment_out(adjustment)


@router.get("/adjustments")
async def list_adjustments(
    principal: View,
    session: DbSession,
    response: Response,
    status: Literal["PROPOSED", "APPROVED", "REJECTED"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> AdjustmentsOut:
    """The checker's queue is ``status=PROPOSED``."""
    response.headers.update(NO_STORE)
    rows, total = await adjustments.adjustments(session, status, limit, offset)
    return AdjustmentsOut(items=[_adjustment_out(a) for a in rows], total=total)


async def _decide(
    adjustment_id: uuid.UUID,
    body: DecisionIn,
    principal: AdminPrincipal,
    session: DbSession,
    request: Request,
    *,
    approve: bool,
) -> AdjustmentOut:
    adjustment = await adjustments.decide(
        session, adjustment_id, admin_id=principal.admin_id, approve=approve, note=body.note,
        now=dt.datetime.now(dt.UTC),
    )  # fmt: skip
    action = "adjustment.approve" if approve else "adjustment.reject"
    await _audit(
        session, principal, action, "ledger_adjustment", adjustment.id, request,
        after={"status": adjustment.status, "amount_santim": adjustment.amount_santim},
        reason=body.note,
    )  # fmt: skip
    await session.commit()
    return _adjustment_out(adjustment)


@router.post("/adjustments/{adjustment_id}/approve")
async def approve_adjustment(
    adjustment_id: uuid.UUID,
    body: DecisionIn,
    principal: Approve,
    session: DbSession,
    request: Request,
) -> AdjustmentOut:
    """API-279 (checker, not the maker): posts the adjustment."""
    return await _decide(adjustment_id, body, principal, session, request, approve=True)


@router.post("/adjustments/{adjustment_id}/reject")
async def reject_adjustment(
    adjustment_id: uuid.UUID,
    body: DecisionIn,
    principal: Approve,
    session: DbSession,
    request: Request,
) -> AdjustmentOut:
    return await _decide(adjustment_id, body, principal, session, request, approve=False)


# --------------------------------------------------------------------- payout batches
def _batch_out(b: PayoutBatch) -> BatchOut:
    return BatchOut(
        id=b.id, period_start=b.period_start, period_end=b.period_end, status=b.status,
        total=MoneyOut(amount=b.total_santim), payout_count=b.payout_count,
        created_by=b.created_by, approved_by=b.approved_by, approved_at=b.approved_at,
        executed_by=b.executed_by, executed_at=b.executed_at,
        execution_method=b.execution_method, created_at=b.created_at,
    )  # fmt: skip


async def _detail(session: DbSession, batch: PayoutBatch) -> BatchDetailOut:
    rows = await payouts.batch_payouts(session, batch.id)
    users = await users_by_id(session, list({p.driver_id for p, _ in rows}))
    items = []
    for p, m in rows:
        base = payout_out(p, m).model_dump()
        user = users.get(p.driver_id)
        items.append(
            AdminPayoutOut(
                **base, driver_id=p.driver_id, driver_name=user.full_name if user else None
            )
        )
    return BatchDetailOut(**_batch_out(batch).model_dump(), payouts=items)


@router.post("/payout-batches", status_code=201)
async def generate_batch(
    principal: Payouts,
    session: DbSession,
    directory: FinanceDirectoryDep,
    request: Request,
) -> BatchDetailOut:
    """API-280: drivers owed at least the minimum with a ready payout method, plus drivers'
    own requests. 409 ``NOTHING_TO_PAY`` when there is none. The weekly job does the same
    every Monday 06:00 EAT."""

    async def held_for(ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        return await directory.held_earnings(session, ids)

    batch = await payouts.generate_batch(
        session, admin_id=principal.admin_id, held_for=held_for, now=dt.datetime.now(dt.UTC)
    )
    if batch is None:
        await session.rollback()
        raise AppError(409, "NOTHING_TO_PAY", "No driver is due a payout")
    await _audit(
        session, principal, "payout_batch.generate", "payout_batch", batch.id, request,
        after={"total_santim": batch.total_santim, "payout_count": batch.payout_count},
    )  # fmt: skip
    await session.commit()
    return await _detail(session, batch)


@router.get("/payout-batches")
async def list_batches(
    principal: View,
    session: DbSession,
    response: Response,
    status: Annotated[str | None, Query(pattern=r"^[A-Z_]{4,20}$")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> BatchesOut:
    """API-281."""
    response.headers.update(NO_STORE)
    rows, total = await payouts.batches(session, status, limit, offset)
    return BatchesOut(items=[_batch_out(b) for b in rows], total=total)


@router.get("/payout-batches/{batch_id}")
async def batch_detail(
    batch_id: uuid.UUID, principal: View, session: DbSession, response: Response
) -> BatchDetailOut:
    """API-281: the payouts with masked accounts."""
    response.headers.update(NO_STORE)
    return await _detail(session, await payouts.get_batch(session, batch_id))


@router.post("/payout-batches/{batch_id}/approve")
async def approve_batch(
    batch_id: uuid.UUID, principal: Approve, session: DbSession, request: Request
) -> BatchDetailOut:
    """API-282 (checker: not the admin who generated it)."""
    batch = await payouts.approve_batch(
        session, batch_id, principal.admin_id, dt.datetime.now(dt.UTC)
    )
    await _audit(session, principal, "payout_batch.approve", "payout_batch", batch.id, request)
    await session.commit()
    return await _detail(session, batch)


@router.post("/payout-batches/{batch_id}/cancel")
async def cancel_batch(
    batch_id: uuid.UUID,
    body: BatchCancelIn,
    principal: Payouts,
    session: DbSession,
    request: Request,
) -> BatchDetailOut:
    """Before execution only: every payout goes back to its wallet."""
    batch = await payouts.cancel_batch(session, batch_id, dt.datetime.now(dt.UTC))
    await _audit(
        session, principal, "payout_batch.cancel", "payout_batch", batch.id, request,
        reason=body.reason,
    )  # fmt: skip
    await session.commit()
    return await _detail(session, batch)


@router.post("/payout-batches/{batch_id}/execute")
async def execute_batch(
    batch_id: uuid.UUID,
    principal: Payouts,
    _: StepUp,
    session: DbSession,
    request: Request,
) -> BatchDetailOut:
    """API-283. No payout provider is configured: the batch is paid by manual bank
    transfer. Download the transfer file, pay, then record each payout's result."""
    batch = await payouts.execute_batch(
        session, batch_id, principal.admin_id, dt.datetime.now(dt.UTC)
    )
    await _audit(
        session, principal, "payout_batch.execute", "payout_batch", batch.id, request,
        after={"execution_method": batch.execution_method},
    )  # fmt: skip
    await session.commit()
    return await _detail(session, batch)


@router.get("/payout-batches/{batch_id}/transfer-file")
async def transfer_file(
    batch_id: uuid.UUID,
    principal: Payouts,
    _: StepUp,
    session: DbSession,
    vault: PayoutVaultDep,
    request: Request,
) -> PlainTextResponse:
    """CSV with full account numbers for the payouts still to be paid. Audited."""
    rows = await payouts.batch_payouts(session, batch_id)
    users = await users_by_id(session, list({p.driver_id for p, _ in rows}))
    names = {uid: u.full_name or "" for uid, u in users.items()}
    body = await payouts.transfer_file(session, vault, batch_id, names)
    await _audit(
        session, principal, "payout_batch.transfer_file", "payout_batch", batch_id, request
    )
    await session.commit()
    return PlainTextResponse(
        body,
        media_type="text/csv",
        headers=NO_STORE
        | {"Content-Disposition": f'attachment; filename="payouts-{batch_id}.csv"'},
    )


@router.post("/payouts/{payout_id}/result")
async def record_result(
    payout_id: uuid.UUID,
    body: PayoutResultIn,
    principal: Payouts,
    session: DbSession,
    request: Request,
) -> AdminPayoutOut:
    """Record the bank's outcome for one payout of an executing batch: success confirms the
    ledger; failure returns the money to the driver's wallet. The driver is notified."""
    payout = await payouts.record_result(
        session, payout_id, admin_id=principal.admin_id,
        succeeded=body.outcome == "SUCCEEDED", reference=body.bank_reference,
        reason=body.failure_reason, now=dt.datetime.now(dt.UTC),
    )  # fmt: skip
    await _audit(
        session, principal, "payout.record_result", "payout", payout.id, request,
        after={"status": payout.status, "bank_reference": body.bank_reference},
        reason=body.failure_reason,
    )  # fmt: skip
    await session.commit()
    p, m = await payouts.payout_with_method(session, payout.id)
    user = (await users_by_id(session, [p.driver_id])).get(p.driver_id)
    return AdminPayoutOut(
        **payout_out(p, m).model_dump(), driver_id=p.driver_id,
        driver_name=user.full_name if user else None,
    )  # fmt: skip
