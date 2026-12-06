"""Driver profile: shares its primary key with users (FR-AUTH-04, DOC-09 §4).

``current_trip_id`` gets its foreign key in the migration that creates ``trips`` (as in the
reference schema); ``active_vehicle_id`` got its key with ``vehicles`` (0008).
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
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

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
    active_vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vehicles.id"))
    is_online: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    current_trip_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trips.id", use_alter=True)
    )
    rating_avg: Mapped[decimal.Decimal | None] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    acceptance_rate: Mapped[decimal.Decimal | None] = mapped_column(Numeric(5, 4))
    cancellation_rate: Mapped[decimal.Decimal | None] = mapped_column(Numeric(5, 4))
    completed_trips: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


DOCUMENT_STATUSES = ("PENDING", "APPROVED", "REJECTED", "EXPIRED", "SUPERSEDED")
DRIVER_DOC_TYPES = (
    "NATIONAL_ID", "PASSPORT", "DRIVING_LICENCE", "TIN_CERTIFICATE", "POLICE_CLEARANCE",
    "OPERATOR_LICENCE", "OTHER",
)  # fmt: skip


class DriverDocument(Base):
    """Identity and licence documents (FR-DRV-02, FR-DRV-21). A new upload of the same type
    supersedes pending or rejected ones; an approved one stays valid until the new one is
    reviewed."""

    __tablename__ = "driver_documents"
    __table_args__ = (
        CheckConstraint(one_of("doc_type", DRIVER_DOC_TYPES), name="doc_type"),
        CheckConstraint(one_of("status", DOCUMENT_STATUSES), name="status"),
        Index("ix_driver_documents_driver", "driver_id", "doc_type"),
        Index(
            "ix_driver_documents_expiry",
            "expires_on",
            postgresql_where=text("status = 'APPROVED'"),
        ),
    )
    id: Mapped[UuidPk]
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"))
    doc_type: Mapped[str] = mapped_column(Text)
    front_file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("files.id"))
    back_file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id"))
    document_number: Mapped[str | None] = mapped_column(Text)
    issued_on: Mapped[dt.date | None] = mapped_column(Date)
    expires_on: Mapped[dt.date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING'"))
    rejection_code: Mapped[str | None] = mapped_column(Text)
    rejection_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class DriverStatusHistory(Base):
    __tablename__ = "driver_status_history"
    __table_args__ = (
        CheckConstraint(one_of("actor_type", ("SYSTEM", "ADMIN", "DRIVER")), name="actor_type"),
        Index("ix_driver_status_history_driver", "driver_id", text("created_at DESC")),
    )
    id: Mapped[UuidPk]
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"))
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    actor_type: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[CreatedAt]
