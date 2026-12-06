"""Payments (DOC-09 §3, DOC-16 §8). A cash collection confirmed by the driver is recorded
as a ``CASH`` payment; digital payments (Chapa, telebirr) add attempts, webhooks and refunds
when a provider is connected."""

import datetime as dt
import uuid

from sqlalchemy import CHAR, BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

PURPOSES = ("TRIP", "DRIVER_TOPUP", "CANCELLATION_FEE")
METHODS = ("CASH", "CHAPA", "TELEBIRR", "MPESA")
STATUSES = ("PENDING", "PROCESSING", "SUCCEEDED", "FAILED", "CANCELLED", "EXPIRED")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(one_of("purpose", PURPOSES), name="purpose"),
        CheckConstraint(one_of("method", METHODS), name="method"),
        CheckConstraint(one_of("status", STATUSES), name="status"),
        CheckConstraint("amount_santim > 0", name="amount_santim"),
        Index("ix_payments_trip", "trip_id"),
        Index(
            "ux_payments_one_success_per_trip",
            "trip_id",
            unique=True,
            postgresql_where=text("purpose = 'TRIP' AND status = 'SUCCEEDED'"),
        ),
    )
    id: Mapped[UuidPk]
    purpose: Mapped[str] = mapped_column(Text)
    trip_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trips.id"))
    payer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    method: Mapped[str] = mapped_column(Text)
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'ETB'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING'"))
    provider_tx_ref: Mapped[str | None] = mapped_column(Text, unique=True)
    provider_reference: Mapped[str | None] = mapped_column(Text)
    checkout_url: Mapped[str | None] = mapped_column(Text)
    failure_code: Mapped[str | None] = mapped_column(Text)
    failure_message: Mapped[str | None] = mapped_column(Text)
    succeeded_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
