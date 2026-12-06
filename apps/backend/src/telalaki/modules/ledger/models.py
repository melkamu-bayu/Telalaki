"""Double-entry ledger (ADR-011, DOC-09 §3, DOC-16 §11).

Convention: positive = debit, negative = credit. Entries and transactions are append-only
for the application role (DOC-09 §9); a deferred constraint trigger refuses a transaction
whose entries do not sum to zero. Account balances are a cache of the entries, verified by
the reconciliation job.
"""

import uuid

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UuidPk, one_of

ACCOUNT_TYPES = (
    "DRIVER_WALLET", "CUSTOMER_RECEIVABLE", "PROVIDER_CLEARING", "PLATFORM_BANK",
    "PLATFORM_REVENUE", "PROMO_EXPENSE", "REFUND_EXPENSE", "PAYOUT_CLEARING", "TAX_PAYABLE",
    "ADJUSTMENT",
)  # fmt: skip
TX_TYPES = (
    "TRIP_DIGITAL_SETTLEMENT", "TRIP_CASH_SETTLEMENT", "CANCELLATION_FEE", "DRIVER_TOPUP",
    "PAYOUT", "PAYOUT_REVERSAL", "REFUND", "PROMO", "PROVIDER_SETTLEMENT", "MANUAL_ADJUSTMENT",
)  # fmt: skip


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"
    __table_args__ = (
        # NULLS NOT DISTINCT: one platform account per type even though its owner is NULL.
        UniqueConstraint(
            "account_type",
            "owner_user_id",
            "provider",
            "currency",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(one_of("account_type", ACCOUNT_TYPES), name="account_type"),
    )
    id: Mapped[UuidPk]
    account_type: Mapped[str] = mapped_column(Text)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'ETB'"))
    balance_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    created_at: Mapped[CreatedAt]


class LedgerTransaction(Base):
    __tablename__ = "ledger_transactions"
    __table_args__ = (CheckConstraint(one_of("tx_type", TX_TYPES), name="tx_type"),)
    id: Mapped[UuidPk]
    tx_type: Mapped[str] = mapped_column(Text)
    trip_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trips.id"))
    payment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payments.id"))
    payout_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payouts.id", name="fk_ledger_tx_payout", use_alter=True)
    )
    description: Mapped[str] = mapped_column(Text)
    created_by_admin: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    approved_by_admin: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    idempotency_key: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[CreatedAt]


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint("amount_santim <> 0", name="amount_santim"),
        Index("ix_ledger_entries_account", "account_id", text("created_at DESC")),
        Index("ix_ledger_entries_transaction", "transaction_id"),
    )
    id: Mapped[UuidPk]
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ledger_transactions.id"))
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ledger_accounts.id"))
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[CreatedAt]
