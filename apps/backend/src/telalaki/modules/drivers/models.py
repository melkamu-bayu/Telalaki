"""Driver profile: shares its primary key with users (FR-AUTH-04, DOC-09 §4).

``active_vehicle_id`` and ``current_trip_id`` get their foreign keys in the migrations that
create ``vehicles`` and ``trips`` (as in the reference schema).
"""

import datetime as dt
import decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, one_of

DRIVER_STATUSES = (
    "REGISTERED", "PENDING_REVIEW", "CHANGES_REQUESTED", "ACTIVE", "SUSPENDED", "REJECTED",
    "DEACTIVATED",
)  # fmt: skip


class Driver(Base):
    __tablename__ = "drivers"
    __table_args__ = (
        CheckConstraint(one_of("gender", ("FEMALE", "MALE", "UNDISCLOSED")), name="gender"),
        CheckConstraint(one_of("status", DRIVER_STATUSES), name="status"),
        Index("ix_drivers_status", "status"),
        Index(
            "ux_drivers_current_trip",
            "current_trip_id",
            unique=True,
            postgresql_where=text("current_trip_id IS NOT NULL"),
        ),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    date_of_birth: Mapped[dt.date] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(Text)
    selfie_file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id"))
    emergency_contact_name: Mapped[str | None] = mapped_column(Text)
    emergency_contact_phone: Mapped[str | None] = mapped_column(Text)
    licence_number: Mapped[str | None] = mapped_column(Text)
    licence_class: Mapped[str | None] = mapped_column(Text)
    licence_expiry: Mapped[dt.date | None] = mapped_column(Date)
    national_id_number_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    tin: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'REGISTERED'"))
    status_reason: Mapped[str | None] = mapped_column(Text)
    suspended_until: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    active_vehicle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_online: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    current_trip_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    rating_avg: Mapped[decimal.Decimal | None] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    acceptance_rate: Mapped[decimal.Decimal | None] = mapped_column(Numeric(5, 4))
    cancellation_rate: Mapped[decimal.Decimal | None] = mapped_column(Numeric(5, 4))
    completed_trips: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
