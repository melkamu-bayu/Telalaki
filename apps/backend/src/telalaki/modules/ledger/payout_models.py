"""Driver payouts and manual adjustments (DOC-09 §3, DOC-16 §9/§10, FR-DRV-18/19,
FR-ADM-FIN-03/04).

``payout_methods``, ``payout_batches`` and ``payouts`` follow the reference schema; batch
rows also record who executed the batch and how. ``ledger_adjustments`` is not in the
reference schema: it holds a maker's proposed adjustment until a different admin approves
it (the posting is made only then).
"""

import datetime as dt
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

METHOD_TYPES = ("BANK_ACCOUNT", "TELEBIRR", "CBE_BIRR", "MPESA")
BATCH_STATUSES = ("DRAFT", "APPROVED", "PROCESSING", "COMPLETED", "PARTIALLY_FAILED", "CANCELLED")
PAYOUT_STATUSES = ("PENDING", "PROCESSING", "SUCCEEDED", "FAILED", "CANCELLED")
ADJUSTMENT_STATUSES = ("PROPOSED", "APPROVED", "REJECTED")


class PayoutMethod(Base):
    __tablename__ = "payout_methods"
    __table_args__ = (
        CheckConstraint(one_of("method_type", METHOD_TYPES), name="method_type"),
        CheckConstraint(one_of("status", ("ACTIVE", "REMOVED")), name="status"),
        CheckConstraint("method_type <> 'BANK_ACCOUNT' OR bank_code IS NOT NULL", name="bank_code"),
        Index(
            "ux_payout_methods_default",
            "driver_id",
            unique=True,
            postgresql_where=text("is_default AND status = 'ACTIVE'"),
        ),
    )
    id: Mapped[UuidPk]
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"))
    method_type: Mapped[str] = mapped_column(Text)
    bank_code: Mapped[str | None] = mapped_column(Text)
    account_name: Mapped[str] = mapped_column(Text)
    account_number_enc: Mapped[bytes] = mapped_column(LargeBinary)  # envelope-encrypted
    account_last4: Mapped[str] = mapped_column(CHAR(4))
    is_default: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    usable_from: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))  # 24 h cooling
    status: Mapped[str] = mapped_column(Text, server_default=text("'ACTIVE'"))
    created_at: Mapped[CreatedAt]


class PayoutBatch(Base):
    __tablename__ = "payout_batches"
    __table_args__ = (
        CheckConstraint(one_of("status", BATCH_STATUSES), name="status"),
        CheckConstraint("approved_by IS NULL OR approved_by <> created_by", name="maker_checker"),
        CheckConstraint(
            "execution_method IS NULL OR execution_method IN ('MANUAL_BANK_FILE')",
            name="execution_method",
        ),
    )
    id: Mapped[UuidPk]
    period_start: Mapped[dt.date] = mapped_column(Date)
    period_end: Mapped[dt.date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default=text("'DRAFT'"))
    total_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    payout_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    approved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    executed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    executed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    execution_method: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class Payout(Base):
    __tablename__ = "payouts"
    __table_args__ = (
        CheckConstraint("amount_santim > 0", name="amount_santim"),
        CheckConstraint(one_of("status", PAYOUT_STATUSES), name="status"),
        CheckConstraint(
            one_of("requested_by", ("DRIVER", "SCHEDULE", "ADMIN")), name="requested_by"
        ),
        Index("ix_payouts_driver", "driver_id", text("created_at DESC")),
    )
    id: Mapped[UuidPk]
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payout_batches.id"))
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"))
    payout_method_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payout_methods.id"))
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING'"))
    requested_by: Mapped[str] = mapped_column(Text)
    provider_reference: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    created_at: Mapped[CreatedAt]


class LedgerAdjustment(Base):
    __tablename__ = "ledger_adjustments"
    __table_args__ = (
        CheckConstraint(
            one_of("account_type", ("DRIVER_WALLET", "CUSTOMER_RECEIVABLE")), name="account_type"
        ),
        CheckConstraint(one_of("status", ADJUSTMENT_STATUSES), name="status"),
        CheckConstraint("amount_santim <> 0", name="amount_santim"),
        CheckConstraint("decided_by IS NULL OR decided_by <> requested_by", name="maker_checker"),
        Index("ix_ledger_adjustments_status", "status", "created_at"),
    )
    id: Mapped[UuidPk]
    account_type: Mapped[str] = mapped_column(Text)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    # In the user's favour when positive: credit a driver's wallet, or reduce what a
    # customer owes. Negative: debit the wallet, or add to what the customer owes.
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    trip_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trips.id"))
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("support_tickets.id"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'PROPOSED'"))
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id"))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ledger_transactions.id"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
