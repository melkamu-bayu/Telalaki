"""Customer profile: shares its primary key with users (FR-AUTH-04, DOC-09 §4)."""

import decimal
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Numeric, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, one_of


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(one_of("customer_type", ("INDIVIDUAL", "BUSINESS")), name="customer_type"),
        CheckConstraint(one_of("status", ("ACTIVE", "SUSPENDED")), name="status"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    customer_type: Mapped[str] = mapped_column(Text, server_default=text("'INDIVIDUAL'"))
    business_name: Mapped[str | None] = mapped_column(Text)
    tin: Mapped[str | None] = mapped_column(Text)
    rating_avg: Mapped[decimal.Decimal | None] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    completed_trips: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'ACTIVE'"))
    suspended_reason: Mapped[str | None] = mapped_column(Text)
    referral_code: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
