"""Ledger postings and driver wallets (ADR-011, DOC-16 §9/§11, FR-DRV-05/18).

Every money movement is one balanced transaction: entries sum to zero (checked here and
again by the database at commit), amounts are integer santim, positive = debit. A
transaction's ``idempotency_key`` is unique, so posting the same business event twice
records it once. Accounts keep a cached balance, updated in the same transaction under a
row lock taken in account-id order (no deadlocks between concurrent postings);
:func:`reconcile` re-checks the cache against the entries.

The driver wallet is credit-normal: the balance shown to the driver is minus the account
balance (positive = Telalaki owes the driver, negative = the driver owes Telalaki).
"""

import base64
import datetime as dt
import json
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.ids import uuid7
from telalaki.modules.catalog.api import setting_value
from telalaki.modules.ledger.models import LedgerAccount, LedgerEntry, LedgerTransaction

PLATFORM_ACCOUNTS = frozenset(
    {"PROVIDER_CLEARING", "PLATFORM_BANK", "PLATFORM_REVENUE", "PROMO_EXPENSE",
     "REFUND_EXPENSE", "PAYOUT_CLEARING", "TAX_PAYABLE", "ADJUSTMENT"}
)  # fmt: skip
OWNED_ACCOUNTS = frozenset({"DRIVER_WALLET", "CUSTOMER_RECEIVABLE"})


@dataclass(frozen=True)
class Account:
    """An account by its natural key; created on first use."""

    account_type: str
    owner_user_id: uuid.UUID | None = None
    provider: str | None = None

    def __post_init__(self) -> None:
        if self.account_type in OWNED_ACCOUNTS and self.owner_user_id is None:
            raise ValueError(f"{self.account_type} needs an owner")
        if self.account_type in PLATFORM_ACCOUNTS and self.owner_user_id is not None:
            raise ValueError(f"{self.account_type} has no owner")
        if (self.account_type == "PROVIDER_CLEARING") != (self.provider is not None):
            raise ValueError("a provider is given for PROVIDER_CLEARING only")


def driver_wallet(driver_id: uuid.UUID) -> Account:
    return Account("DRIVER_WALLET", driver_id)


def customer_receivable(customer_id: uuid.UUID) -> Account:
    return Account("CUSTOMER_RECEIVABLE", customer_id)


@dataclass(frozen=True)
class Posted:
    transaction_id: uuid.UUID
    replayed: bool


async def account_id(session: AsyncSession, account: Account) -> uuid.UUID:
    await session.execute(
        insert(LedgerAccount)
        .values(
            id=uuid7(),
            account_type=account.account_type,
            owner_user_id=account.owner_user_id,
            provider=account.provider,
        )
        .on_conflict_do_nothing()
    )
    found = await session.scalar(
        select(LedgerAccount.id).where(
            LedgerAccount.account_type == account.account_type,
            LedgerAccount.owner_user_id.is_not_distinct_from(account.owner_user_id),
            LedgerAccount.provider.is_not_distinct_from(account.provider),
            LedgerAccount.currency == "ETB",
        )
    )
    if found is None:  # pragma: no cover - inserted or present above
        raise RuntimeError("ledger account vanished")
    return found


async def post(
    session: AsyncSession,
    *,
    tx_type: str,
    description: str,
    lines: Sequence[tuple[Account, int]],
    idempotency_key: str,
    trip_id: uuid.UUID | None = None,
    payment_id: uuid.UUID | None = None,
    payout_id: uuid.UUID | None = None,
    created_by_admin: uuid.UUID | None = None,
    approved_by_admin: uuid.UUID | None = None,
) -> Posted:
    """Record one balanced transaction (the caller commits)."""
    if any(not isinstance(amount, int) or isinstance(amount, bool) for _, amount in lines):
        raise TypeError("ledger amounts are integer santim")
    merged: dict[Account, int] = defaultdict(int)
    for account, amount in lines:
        merged[account] += amount
    entries = {a: v for a, v in merged.items() if v != 0}
    if sum(entries.values()) != 0:
        raise ValueError(f"unbalanced posting for {idempotency_key}: {sum(entries.values())}")
    if len(entries) < 2:
        raise ValueError(f"a posting needs two accounts ({idempotency_key})")

    tx_id = await session.scalar(
        insert(LedgerTransaction)
        .values(
            id=uuid7(),
            tx_type=tx_type,
            trip_id=trip_id,
            payment_id=payment_id,
            payout_id=payout_id,
            description=description,
            created_by_admin=created_by_admin,
            approved_by_admin=approved_by_admin,
            idempotency_key=idempotency_key,
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
        .returning(LedgerTransaction.id)
    )
    if tx_id is None:
        existing = await session.scalar(
            select(LedgerTransaction.id).where(LedgerTransaction.idempotency_key == idempotency_key)
        )
        if existing is None:  # pragma: no cover - the conflict means it exists
            raise RuntimeError("ledger transaction vanished")
        return Posted(existing, True)

    ids = {account: await account_id(session, account) for account in entries}
    for account in sorted(entries, key=lambda a: ids[a]):
        amount = entries[account]
        session.add(
            LedgerEntry(transaction_id=tx_id, account_id=ids[account], amount_santim=amount)
        )
        await session.execute(
            update(LedgerAccount)
            .where(LedgerAccount.id == ids[account])
            .values(balance_santim=LedgerAccount.balance_santim + amount)
        )
    await session.flush()
    return Posted(tx_id, False)


# --- driver wallet ------------------------------------------------------------------------


@dataclass(frozen=True)
class WalletLimits:
    warning_santim: int
    blocking_santim: int


async def _int_setting(session: AsyncSession, key: str) -> int:
    value = await setting_value(session, key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise LookupError(f"setting {key} must be an integer")
    return value


async def wallet_limits(session: AsyncSession) -> WalletLimits:
    return WalletLimits(
        await _int_setting(session, "wallet.warning_limit_santim"),
        await _int_setting(session, "wallet.blocking_limit_santim"),
    )


async def wallet_balance(session: AsyncSession, driver_id: uuid.UUID) -> int:
    """The driver's balance as shown to them: positive = Telalaki owes the driver."""
    cached = await session.scalar(
        select(LedgerAccount.balance_santim).where(
            LedgerAccount.account_type == "DRIVER_WALLET",
            LedgerAccount.owner_user_id == driver_id,
            LedgerAccount.currency == "ETB",
        )
    )
    return -(cached or 0)


@dataclass(frozen=True)
class PostingLine:
    account_type: str
    owner_user_id: uuid.UUID | None
    amount_santim: int  # positive = debit


@dataclass(frozen=True)
class TripPosting:
    transaction_id: uuid.UUID
    tx_type: str
    description: str
    created_at: dt.datetime
    lines: list[PostingLine]


async def trip_postings(session: AsyncSession, trip_id: uuid.UUID) -> list[TripPosting]:
    """The trip's ledger transactions, oldest first (admin trip detail, AS-14 Money tab)."""
    rows = (
        await session.execute(
            select(LedgerTransaction, LedgerEntry, LedgerAccount)
            .join(LedgerEntry, LedgerEntry.transaction_id == LedgerTransaction.id)
            .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
            .where(LedgerTransaction.trip_id == trip_id)
            .order_by(
                LedgerTransaction.created_at, LedgerTransaction.id, LedgerEntry.amount_santim.desc()
            )
        )
    ).all()
    postings: dict[uuid.UUID, TripPosting] = {}
    for tx, entry, account in rows:
        posting = postings.setdefault(
            tx.id, TripPosting(tx.id, tx.tx_type, tx.description, tx.created_at, [])
        )
        posting.lines.append(
            PostingLine(account.account_type, account.owner_user_id, entry.amount_santim)
        )
    return list(postings.values())


def customers_owing() -> Select[Any]:
    """Ids of customers with an unpaid balance (admin filter)."""
    return select(LedgerAccount.owner_user_id).where(
        LedgerAccount.account_type == "CUSTOMER_RECEIVABLE",
        LedgerAccount.currency == "ETB",
        LedgerAccount.balance_santim > 0,
    )


async def receivable_balance(session: AsyncSession, customer_id: uuid.UUID) -> int:
    """What the customer owes Telalaki (unpaid cancellation fees, DOC-16 §7); never negative
    in normal operation."""
    cached = await session.scalar(
        select(LedgerAccount.balance_santim).where(
            LedgerAccount.account_type == "CUSTOMER_RECEIVABLE",
            LedgerAccount.owner_user_id == customer_id,
            LedgerAccount.currency == "ETB",
        )
    )
    return cached or 0


def wallet_state(balance: int, limits: WalletLimits) -> str:
    """BLOCKED at or below the blocking limit (FR-DRV-05: online only above it)."""
    if balance <= limits.blocking_santim:
        return "BLOCKED"
    if balance <= limits.warning_santim:
        return "WARNING"
    return "OK"


async def wallet_blocked(session: AsyncSession, driver_id: uuid.UUID) -> bool:
    limits = await wallet_limits(session)
    return wallet_state(await wallet_balance(session, driver_id), limits) == "BLOCKED"


@dataclass(frozen=True)
class WalletLine:
    id: uuid.UUID
    created_at: dt.datetime
    tx_type: str
    description: str
    trip_id: uuid.UUID | None
    amount_santim: int  # driver's view: positive = credited to the driver


def _cursor(at: dt.datetime, entry_id: uuid.UUID) -> str:
    raw = json.dumps([at.isoformat(), str(entry_id)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[dt.datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        at, entry_id = json.loads(raw)
        return dt.datetime.fromisoformat(at), uuid.UUID(entry_id)
    except (ValueError, TypeError) as exc:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Validation error",
            errors=[
                {"field": "cursor", "code": "invalid", "message": "Start from the first page."}
            ],
        ) from exc


async def wallet_lines(
    session: AsyncSession, driver_id: uuid.UUID, cursor: str | None, limit: int
) -> tuple[list[WalletLine], str | None]:
    """The driver's statement, newest first (API-085)."""
    query = (
        select(
            LedgerEntry.id,
            LedgerEntry.created_at,
            LedgerEntry.amount_santim,
            LedgerTransaction.tx_type,
            LedgerTransaction.description,
            LedgerTransaction.trip_id,
        )
        .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
        .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
        .where(
            LedgerAccount.account_type == "DRIVER_WALLET",
            LedgerAccount.owner_user_id == driver_id,
        )
        .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
        .limit(limit + 1)
    )
    if cursor:
        at, entry_id = _decode_cursor(cursor)
        query = query.where(
            func.row(LedgerEntry.created_at, LedgerEntry.id) < func.row(at, entry_id)
        )
    rows = (await session.execute(query)).all()
    lines = [
        WalletLine(r.id, r.created_at, r.tx_type, r.description, r.trip_id, -r.amount_santim)
        for r in rows[:limit]
    ]
    more = len(rows) > limit
    return lines, (_cursor(lines[-1].created_at, lines[-1].id) if more and lines else None)


# --- reconciliation -----------------------------------------------------------------------


@dataclass(frozen=True)
class Reconciliation:
    unbalanced_transactions: list[uuid.UUID]
    balance_mismatches: list[uuid.UUID]  # accounts whose cached balance differs

    @property
    def ok(self) -> bool:
        return not self.unbalanced_transactions and not self.balance_mismatches


async def reconcile(session: AsyncSession) -> Reconciliation:
    """DOC-16 §11 nightly check: every transaction sums to zero and every cached balance
    equals the sum of its entries."""
    unbalanced = (
        await session.scalars(
            select(LedgerTransaction.id)
            .outerjoin(LedgerEntry, LedgerEntry.transaction_id == LedgerTransaction.id)
            .group_by(LedgerTransaction.id)
            .having(
                (func.coalesce(func.sum(LedgerEntry.amount_santim), 0) != 0)
                | (func.count(LedgerEntry.id) < 2)
            )
        )
    ).all()
    sums = (
        select(LedgerEntry.account_id, func.sum(LedgerEntry.amount_santim).label("total"))
        .group_by(LedgerEntry.account_id)
        .subquery()
    )
    mismatched = (
        await session.scalars(
            select(LedgerAccount.id)
            .outerjoin(sums, sums.c.account_id == LedgerAccount.id)
            .where(LedgerAccount.balance_santim != func.coalesce(sums.c.total, 0))
        )
    ).all()
    return Reconciliation(list(unbalanced), list(mismatched))
