"""Driver payouts (FR-DRV-18/19, FR-ADM-FIN-04, DOC-16 §10, DOC-15 §13).

Ledger (DOC-16 §11). The money leaves the wallet when a payout is created, so it cannot be
paid twice or requested again:

    created:   Dr DRIVER_WALLET Y;   Cr PAYOUT_CLEARING Y     (PAYOUT)
    confirmed: Dr PAYOUT_CLEARING Y; Cr PLATFORM_BANK Y       (PAYOUT)
    failed or cancelled: the creation is reversed              (PAYOUT_REVERSAL)

Payable = wallet balance - held earnings (trips with an open incident, computed by the
caller). Payouts go to the driver's default method once its cooling period has passed.

Execution. No payout provider is configured (Chapa Transfers needs credentials), so a batch
is executed as DOC-16 §10's manual bank transfer: finance downloads the transfer file, pays
from the platform bank, then records each payout as succeeded (with the bank reference) or
failed. Nothing here claims money was sent before finance records it.
"""

import csv
import datetime as dt
import io
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.outbox import OutboxEvent
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.ledger.models import LedgerAccount
from telalaki.modules.ledger.payout_models import Payout, PayoutBatch, PayoutMethod
from telalaki.modules.ledger.payout_vault import PayoutVault
from telalaki.modules.ledger.service import (
    Account,
    _int_setting,
    account_id,
    driver_wallet,
    post,
    wallet_balance,
)

EAT = dt.timezone(dt.timedelta(hours=3), "EAT")
MAX_METHODS = 5
FINAL = ("SUCCEEDED", "FAILED", "CANCELLED")
OPEN = ("PENDING", "PROCESSING")
BATCH_LOCK_KEY = 0x7E1A_0001  # one batch generation at a time

HeldFor = Callable[[list[uuid.UUID]], Awaitable[dict[uuid.UUID, int]]]


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


def _conflict(code: str, title: str, detail: str | None = None) -> AppError:
    return AppError(409, code, title, detail=detail)


def birr(santim: int) -> str:
    return f"{santim / 100:,.2f}"


@dataclass(frozen=True)
class PayoutLimits:
    minimum_santim: int
    requests_per_day: int
    cooling_hours: int


async def payout_limits(session: AsyncSession) -> PayoutLimits:
    return PayoutLimits(
        await _int_setting(session, "payout.minimum_santim"),
        await _int_setting(session, "payout.driver_requests_per_day"),
        await _int_setting(session, "payout.method_cooling_hours"),
    )


async def lock_wallet(session: AsyncSession, driver_id: uuid.UUID) -> None:
    """Serialise money leaving one wallet (payout requests, batch generation)."""
    wallet = await account_id(session, driver_wallet(driver_id))
    await session.execute(
        select(LedgerAccount.id).where(LedgerAccount.id == wallet).with_for_update()
    )


# ------------------------------------------------------------------- payout methods
@dataclass(frozen=True)
class NewMethod:
    method_type: str
    bank_code: str | None
    account_name: str
    account_number: str
    make_default: bool


async def methods_of(session: AsyncSession, driver_id: uuid.UUID) -> list[PayoutMethod]:
    rows = await session.scalars(
        select(PayoutMethod)
        .where(PayoutMethod.driver_id == driver_id, PayoutMethod.status == "ACTIVE")
        .order_by(PayoutMethod.created_at)
    )
    return list(rows)


async def add_method(
    session: AsyncSession,
    vault: PayoutVault,
    driver_id: uuid.UUID,
    new: NewMethod,
    now: dt.datetime,
) -> PayoutMethod:
    """API-088 (the caller has checked the OTP and commits). Usable after the cooling
    period; the driver is told by SMS and push so a takeover is noticed (FR-DRV-19)."""
    existing = await methods_of(session, driver_id)
    if len(existing) >= MAX_METHODS:
        raise _conflict(
            "TOO_MANY_PAYOUT_METHODS",
            "Too many payout methods",
            f"Remove one first (max {MAX_METHODS}).",
        )
    limits = await payout_limits(session)
    method_id = uuid.uuid4()
    usable_from = now + dt.timedelta(hours=limits.cooling_hours)
    default = new.make_default or not any(m.is_default for m in existing)
    if default:
        await session.execute(
            update(PayoutMethod)
            .where(PayoutMethod.driver_id == driver_id, PayoutMethod.is_default.is_(True))
            .values(is_default=False)
        )
    method = PayoutMethod(
        id=method_id,
        driver_id=driver_id,
        method_type=new.method_type,
        bank_code=new.bank_code,
        account_name=new.account_name,
        account_number_enc=vault.seal(method_id, new.account_number),
        account_last4=new.account_number[-4:],
        is_default=default,
        usable_from=usable_from,
    )
    session.add(method)
    session.add(
        OutboxEvent(
            aggregate_type="driver",
            aggregate_id=driver_id,
            event_type="payout_method.added",
            payload={
                "last4": method.account_last4,
                "usable_from": usable_from.astimezone(EAT).strftime("%Y-%m-%d %H:%M"),
                "method_id": str(method_id),
            },
        )
    )
    await session.flush()
    return method


async def remove_method(session: AsyncSession, driver_id: uuid.UUID, method_id: uuid.UUID) -> None:
    """API-089. Refused while an open payout uses it; removing the default makes the
    oldest remaining method the default."""
    method = await session.scalar(
        select(PayoutMethod)
        .where(
            PayoutMethod.id == method_id,
            PayoutMethod.driver_id == driver_id,
            PayoutMethod.status == "ACTIVE",
        )
        .with_for_update()
    )
    if method is None:
        raise _not_found()
    busy = await session.scalar(
        select(Payout.id)
        .where(Payout.payout_method_id == method_id, Payout.status.in_(OPEN))
        .limit(1)
    )
    if busy is not None:
        raise _conflict(
            "PAYOUT_METHOD_IN_USE", "This method has a payout in progress",
            "Remove it after the payout is finished.",
        )  # fmt: skip
    method.status = "REMOVED"
    was_default, method.is_default = method.is_default, False
    await session.flush()
    if was_default:
        rest = await methods_of(session, driver_id)
        if rest:
            rest[0].is_default = True
    await session.flush()


async def _default_method(session: AsyncSession, driver_id: uuid.UUID) -> PayoutMethod | None:
    return await session.scalar(
        select(PayoutMethod).where(
            PayoutMethod.driver_id == driver_id,
            PayoutMethod.status == "ACTIVE",
            PayoutMethod.is_default.is_(True),
        )
    )


# ------------------------------------------------------------------- payouts
async def _create(
    session: AsyncSession,
    driver_id: uuid.UUID,
    method: PayoutMethod,
    amount: int,
    requested_by: str,
    batch_id: uuid.UUID | None,
) -> Payout:
    payout = Payout(
        id=uuid.uuid4(),
        batch_id=batch_id,
        driver_id=driver_id,
        payout_method_id=method.id,
        amount_santim=amount,
        requested_by=requested_by,
    )
    session.add(payout)
    await session.flush()
    await post(
        session,
        tx_type="PAYOUT",
        description=f"Payout to account ending {method.account_last4}",
        lines=[(driver_wallet(driver_id), amount), (Account("PAYOUT_CLEARING"), -amount)],
        idempotency_key=f"payout:{payout.id}:created",
        payout_id=payout.id,
    )
    return payout


@dataclass(frozen=True)
class Payable:
    balance: int
    held: int
    payable: int
    minimum: int
    method: PayoutMethod | None
    method_ready: bool  # the default method's cooling period has passed
    requests_left_today: int


async def payable(
    session: AsyncSession, driver_id: uuid.UUID, held: int, now: dt.datetime
) -> Payable:
    limits = await payout_limits(session)
    balance = await wallet_balance(session, driver_id)
    method = await _default_method(session, driver_id)
    midnight = dt.datetime.combine(now.astimezone(EAT).date(), dt.time(), EAT)
    today = await session.scalar(
        select(func.count())
        .select_from(Payout)
        .where(
            Payout.driver_id == driver_id,
            Payout.requested_by == "DRIVER",
            Payout.created_at >= midnight,
        )
    )
    return Payable(
        balance=balance,
        held=held,
        payable=max(0, balance - held),
        minimum=limits.minimum_santim,
        method=method,
        method_ready=method is not None and method.usable_from <= now,
        requests_left_today=max(0, limits.requests_per_day - (today or 0)),
    )


async def request_payout(
    session: AsyncSession,
    driver_id: uuid.UUID,
    amount: int | None,
    held: int,
    now: dt.datetime,
) -> Payout:
    """API-091: the whole payable balance unless ``amount`` is given. Paid with the next
    batch (the caller commits)."""
    await lock_wallet(session, driver_id)
    state = await payable(session, driver_id, held, now)
    if state.method is None:
        raise _conflict("PAYOUT_METHOD_REQUIRED", "Add a payout method first")
    if not state.method_ready:
        raise _conflict(
            "PAYOUT_METHOD_COOLING", "Your payout method is not active yet",
            f"It can be used from {state.method.usable_from.astimezone(EAT):%Y-%m-%d %H:%M}.",
        )  # fmt: skip
    if state.requests_left_today == 0:
        raise AppError(429, "PAYOUT_LIMIT_REACHED", "You can request one payout a day")
    want = state.payable if amount is None else amount
    if want < state.minimum or want > state.payable:
        raise _conflict(
            "PAYOUT_AMOUNT_NOT_ALLOWED", "This amount cannot be paid out",
            f"Between {birr(state.minimum)} and {birr(state.payable)} ETB"
            + (f" ({birr(state.held)} ETB is held while an incident is open)." if held else "."),
        )  # fmt: skip
    return await _create(session, driver_id, state.method, want, "DRIVER", None)


async def driver_payouts(
    session: AsyncSession, driver_id: uuid.UUID, limit: int
) -> list[tuple[Payout, PayoutMethod]]:
    rows = await session.execute(
        select(Payout, PayoutMethod)
        .join(PayoutMethod, PayoutMethod.id == Payout.payout_method_id)
        .where(Payout.driver_id == driver_id)
        .order_by(Payout.created_at.desc())
        .limit(limit)
    )
    return [(p, m) for p, m in rows.all()]


async def payout_with_method(
    session: AsyncSession, payout_id: uuid.UUID
) -> tuple[Payout, PayoutMethod]:
    row = (
        await session.execute(
            select(Payout, PayoutMethod)
            .join(PayoutMethod, PayoutMethod.id == Payout.payout_method_id)
            .where(Payout.id == payout_id)
        )
    ).first()
    if row is None:
        raise _not_found()
    return row[0], row[1]


# ------------------------------------------------------------------- batches
async def generate_batch(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID | None,
    held_for: HeldFor,
    now: dt.datetime,
) -> PayoutBatch | None:
    """API-280 / the Monday job: drivers whose payable balance reaches the minimum and whose
    default method is ready, plus drivers' own requests not yet in a batch. None when there
    is nothing to pay (the caller commits)."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": BATCH_LOCK_KEY})
    limits = await payout_limits(session)
    today = now.astimezone(EAT).date()
    batch = PayoutBatch(
        id=uuid.uuid4(),
        period_start=today - dt.timedelta(days=7),
        period_end=today,
        created_by=admin_id,
    )
    session.add(batch)
    await session.flush()
    waiting = list(
        await session.scalars(
            select(Payout)
            .where(Payout.batch_id.is_(None), Payout.status == "PENDING")
            .with_for_update()
        )
    )
    for payout in waiting:
        payout.batch_id = batch.id
    busy = {
        d for d in await session.scalars(select(Payout.driver_id).where(Payout.status.in_(OPEN)))
    }
    # Wallets in credit by at least the minimum (cached balance is negative: credit).
    owed = list(
        await session.scalars(
            select(LedgerAccount.owner_user_id).where(
                LedgerAccount.account_type == "DRIVER_WALLET",
                LedgerAccount.currency == "ETB",
                LedgerAccount.balance_santim <= -limits.minimum_santim,
            )
        )
    )
    candidates = [d for d in owed if d is not None and d not in busy]
    held = await held_for(candidates) if candidates else {}
    created = list(waiting)
    for driver_id in candidates:
        method = await _default_method(session, driver_id)
        if method is None or method.usable_from > now:
            continue
        await lock_wallet(session, driver_id)
        amount = await wallet_balance(session, driver_id) - held.get(driver_id, 0)
        if amount < limits.minimum_santim:
            continue
        requested_by = "ADMIN" if admin_id else "SCHEDULE"
        created.append(await _create(session, driver_id, method, amount, requested_by, batch.id))
    if not created:
        await session.delete(batch)
        await session.flush()
        return None
    batch.payout_count = len(created)
    batch.total_santim = sum(p.amount_santim for p in created)
    await session.flush()
    return batch


async def _batch(session: AsyncSession, batch_id: uuid.UUID) -> PayoutBatch:
    batch = await session.scalar(
        select(PayoutBatch).where(PayoutBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise _not_found()
    return batch


def _wrong_state(batch: PayoutBatch, action: str) -> AppError:
    return _conflict(
        "INVALID_STATE_TRANSITION", "This is not possible at this stage",
        f"A {batch.status.lower()} batch cannot be {action}.",
    )  # fmt: skip


async def batch_payouts(
    session: AsyncSession, batch_id: uuid.UUID
) -> list[tuple[Payout, PayoutMethod]]:
    rows = await session.execute(
        select(Payout, PayoutMethod)
        .join(PayoutMethod, PayoutMethod.id == Payout.payout_method_id)
        .where(Payout.batch_id == batch_id)
        .order_by(Payout.amount_santim.desc(), Payout.id)
    )
    return [(p, m) for p, m in rows.all()]


async def approve_batch(
    session: AsyncSession, batch_id: uuid.UUID, admin_id: uuid.UUID, now: dt.datetime
) -> PayoutBatch:
    """API-282: checker, not the admin who generated it."""
    batch = await _batch(session, batch_id)
    if batch.status != "DRAFT":
        raise _wrong_state(batch, "approved")
    if batch.created_by == admin_id:
        raise AppError(
            403, "MAKER_CHECKER", "Another admin must approve",
            detail="You generated this batch.",
        )  # fmt: skip
    batch.status, batch.approved_by, batch.approved_at = "APPROVED", admin_id, now
    await session.flush()
    return batch


async def _reverse(session: AsyncSession, payout: Payout, why: str) -> None:
    await post(
        session,
        tx_type="PAYOUT_REVERSAL",
        description=f"Payout returned to the wallet ({why})",
        lines=[
            (Account("PAYOUT_CLEARING"), payout.amount_santim),
            (driver_wallet(payout.driver_id), -payout.amount_santim),
        ],
        idempotency_key=f"payout:{payout.id}:reversed",
        payout_id=payout.id,
    )


async def cancel_batch(session: AsyncSession, batch_id: uuid.UUID, now: dt.datetime) -> PayoutBatch:
    """Before execution only: every payout returns to its wallet."""
    batch = await _batch(session, batch_id)
    if batch.status not in ("DRAFT", "APPROVED"):
        raise _wrong_state(batch, "cancelled")
    for payout, _ in await batch_payouts(session, batch.id):
        payout.status, payout.processed_at = "CANCELLED", now
        await _reverse(session, payout, "batch cancelled")
    batch.status = "CANCELLED"
    await session.flush()
    return batch


async def execute_batch(
    session: AsyncSession, batch_id: uuid.UUID, admin_id: uuid.UUID, now: dt.datetime
) -> PayoutBatch:
    """API-283: manual bank transfer (no provider is configured). The batch and its
    payouts become PROCESSING; finance pays from the transfer file and records results."""
    batch = await _batch(session, batch_id)
    if batch.status != "APPROVED":
        raise _wrong_state(batch, "executed")
    batch.status, batch.executed_by, batch.executed_at = "PROCESSING", admin_id, now
    batch.execution_method = "MANUAL_BANK_FILE"
    await session.execute(
        update(Payout)
        .where(Payout.batch_id == batch.id, Payout.status == "PENDING")
        .values(status="PROCESSING")
    )
    await session.flush()
    return batch


def _text_cell(value: str) -> str:
    """Free text in the CSV never starts a spreadsheet formula (CSV injection)."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


async def transfer_file(
    session: AsyncSession, vault: PayoutVault, batch_id: uuid.UUID, names: dict[uuid.UUID, str]
) -> str:
    """CSV for the bank: one row per payout still to be paid (the caller audits it)."""
    batch = await session.get(PayoutBatch, batch_id)
    if batch is None:
        raise _not_found()
    if batch.status != "PROCESSING":
        raise _wrong_state(batch, "paid from a transfer file")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        ["payout_id", "driver", "method", "bank_code", "account_name", "account_number",
         "amount_etb", "reference"]
    )  # fmt: skip
    for payout, method in await batch_payouts(session, batch.id):
        if payout.status != "PROCESSING":
            continue
        writer.writerow(
            [str(payout.id), _text_cell(names.get(payout.driver_id, "")), method.method_type,
             method.bank_code or "", _text_cell(method.account_name),
             vault.open(method.id, method.account_number_enc),
             f"{payout.amount_santim / 100:.2f}", f"TLK-{str(payout.id)[:8].upper()}"]
        )  # fmt: skip
    return out.getvalue()


async def record_result(
    session: AsyncSession,
    payout_id: uuid.UUID,
    *,
    admin_id: uuid.UUID,
    succeeded: bool,
    reference: str | None,
    reason: str | None,
    now: dt.datetime,
) -> Payout:
    """Finance records what the bank did. Success confirms the ledger; failure returns the
    money to the wallet. The driver is told either way (the caller commits)."""
    payout = await session.scalar(select(Payout).where(Payout.id == payout_id).with_for_update())
    if payout is None:
        raise _not_found()
    if payout.status != "PROCESSING":
        raise _conflict(
            "INVALID_STATE_TRANSITION", "This is not possible at this stage",
            f"The payout is {payout.status.lower()}.",
        )  # fmt: skip
    method = await session.get(PayoutMethod, payout.payout_method_id)
    assert method is not None
    payout.processed_at, payout.recorded_by = now, admin_id
    if succeeded:
        payout.status, payout.provider_reference = "SUCCEEDED", reference
        await post(
            session,
            tx_type="PAYOUT",
            description=f"Payout paid by bank transfer ({reference})",
            lines=[
                (Account("PAYOUT_CLEARING"), payout.amount_santim),
                (Account("PLATFORM_BANK"), -payout.amount_santim),
            ],
            idempotency_key=f"payout:{payout.id}:confirmed",
            payout_id=payout.id,
        )
    else:
        payout.status, payout.failure_reason = "FAILED", reason
        await _reverse(session, payout, "payout failed")
    session.add(
        OutboxEvent(
            aggregate_type="driver",
            aggregate_id=payout.driver_id,
            event_type="payout.succeeded" if succeeded else "payout.failed",
            payload={
                "payout_id": str(payout.id),
                "amount_santim": payout.amount_santim,
                "last4": method.account_last4,
            },
        )
    )
    await session.flush()
    if payout.batch_id is not None:
        await _settle_batch(session, payout.batch_id)
    return payout


async def _settle_batch(session: AsyncSession, batch_id: uuid.UUID) -> None:
    batch = await _batch(session, batch_id)
    statuses = [p.status for p, _ in await batch_payouts(session, batch_id)]
    if batch.status == "PROCESSING" and all(s in FINAL for s in statuses):
        batch.status = (
            "COMPLETED" if all(s == "SUCCEEDED" for s in statuses) else "PARTIALLY_FAILED"
        )
        await session.flush()


async def batches(
    session: AsyncSession, status: str | None, limit: int, offset: int
) -> tuple[list[PayoutBatch], int]:
    query = select(PayoutBatch)
    if status is not None:
        query = query.where(PayoutBatch.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(PayoutBatch.created_at.desc(), PayoutBatch.id).limit(limit).offset(offset)
    )
    return list(rows), total


async def get_batch(session: AsyncSession, batch_id: uuid.UUID) -> PayoutBatch:
    batch = await session.get(PayoutBatch, batch_id)
    if batch is None:
        raise _not_found()
    return batch


async def weekly_batch(
    session: AsyncSession, held_for: HeldFor, now: dt.datetime
) -> PayoutBatch | None:
    """The Monday 06:00 EAT job (DOC-16 §10): a DRAFT batch for finance to approve. Audited
    as the system; commits."""
    batch = await generate_batch(session, admin_id=None, held_for=held_for, now=now)
    if batch is None:
        await session.rollback()
        return None
    await record(
        session,
        AuditEntry(
            actor_type="SYSTEM", actor_id=None, action="payout_batch.generate",
            entity_type="payout_batch", entity_id=str(batch.id),
            after_state={"total_santim": batch.total_santim, "payout_count": batch.payout_count},
        ),
    )  # fmt: skip
    await session.commit()
    return batch
