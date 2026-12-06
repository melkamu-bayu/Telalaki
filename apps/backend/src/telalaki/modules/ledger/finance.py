"""Ledger views for finance staff: any account's statement (API-277) and each driver's
wallet flows for cash reconciliation (API-276, FR-ADM-FIN-03)."""

import datetime as dt
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.ledger.models import LedgerAccount, LedgerEntry, LedgerTransaction
from telalaki.modules.ledger.service import _cursor, _decode_cursor


@dataclass(frozen=True)
class AccountInfo:
    id: uuid.UUID
    account_type: str
    owner_user_id: uuid.UUID | None
    balance_santim: int  # ledger sign: positive = debit balance


@dataclass(frozen=True)
class StatementLine:
    entry_id: uuid.UUID
    transaction_id: uuid.UUID
    created_at: dt.datetime
    tx_type: str
    description: str
    trip_id: uuid.UUID | None
    payout_id: uuid.UUID | None
    amount_santim: int  # positive = debit


async def account_info(session: AsyncSession, account_id: uuid.UUID) -> AccountInfo | None:
    a = await session.get(LedgerAccount, account_id)
    return AccountInfo(a.id, a.account_type, a.owner_user_id, a.balance_santim) if a else None


async def statement(
    session: AsyncSession, account_id: uuid.UUID, cursor: str | None, limit: int
) -> tuple[list[StatementLine], str | None]:
    """Newest first."""
    query = (
        select(LedgerEntry, LedgerTransaction)
        .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
        .where(LedgerEntry.account_id == account_id)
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
        StatementLine(e.id, t.id, e.created_at, t.tx_type, t.description, t.trip_id,
                      t.payout_id, e.amount_santim)
        for e, t in rows[:limit]
    ]  # fmt: skip
    more = len(rows) > limit
    return lines, (_cursor(lines[-1].created_at, lines[-1].entry_id) if more and lines else None)


@dataclass
class WalletFlows:
    wallet_account_id: uuid.UUID
    balance_santim: int  # driver's view: positive = Telalaki owes the driver
    # Driver's view per transaction type in the period (positive = credited to the driver).
    by_type: dict[str, int] = field(default_factory=dict)
    last_settlement_at: dt.datetime | None = None  # last top-up or payout


async def wallet_flows(
    session: AsyncSession, driver_ids: list[uuid.UUID], start: dt.datetime, end: dt.datetime
) -> dict[uuid.UUID, WalletFlows]:
    if not driver_ids:
        return {}
    accounts = (
        await session.execute(
            select(
                LedgerAccount.owner_user_id, LedgerAccount.id, LedgerAccount.balance_santim
            ).where(
                LedgerAccount.account_type == "DRIVER_WALLET",
                LedgerAccount.currency == "ETB",
                LedgerAccount.owner_user_id.in_(driver_ids),
            )
        )
    ).all()
    out = {owner: WalletFlows(aid, -balance) for owner, aid, balance in accounts if owner}
    by_account = {f.wallet_account_id: owner for owner, f in out.items()}
    sums = await session.execute(
        select(
            LedgerEntry.account_id, LedgerTransaction.tx_type, func.sum(LedgerEntry.amount_santim)
        )
        .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
        .where(
            LedgerEntry.account_id.in_(by_account),
            LedgerEntry.created_at >= start,
            LedgerEntry.created_at < end,
        )
        .group_by(LedgerEntry.account_id, LedgerTransaction.tx_type)
    )
    for account, tx_type, total in sums.all():
        out[by_account[account]].by_type[tx_type] = -int(total)
    last = await session.execute(
        select(LedgerEntry.account_id, func.max(LedgerEntry.created_at))
        .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
        .where(
            LedgerEntry.account_id.in_(by_account),
            LedgerTransaction.tx_type.in_(("DRIVER_TOPUP", "PAYOUT")),
        )
        .group_by(LedgerEntry.account_id)
    )
    for account, at in last.all():
        out[by_account[account]].last_settlement_at = at
    return out


async def drivers_with_balance(session: AsyncSession) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(LedgerAccount.owner_user_id).where(
            LedgerAccount.account_type == "DRIVER_WALLET",
            LedgerAccount.currency == "ETB",
            LedgerAccount.balance_santim != 0,
        )
    )
    return [r for r in rows if r is not None]
