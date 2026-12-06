"""Dispatch (DOC-09 §3, DOC-15 §6-7): offers sent to drivers and driver assignments."""

import datetime as dt
import decimal
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import UuidPk, one_of

OFFER_STATUSES = ("PENDING", "ACCEPTED", "DECLINED", "EXPIRED", "CANCELLED")
ASSIGNMENT_SOURCES = ("AUTO_OFFER", "ADMIN_MANUAL")
END_REASONS = ("COMPLETED", "DRIVER_CANCELLED", "REASSIGNED", "TRIP_CANCELLED")


class TripOffer(Base):
    __tablename__ = "trip_offers"
    __table_args__ = (
        CheckConstraint(one_of("status", OFFER_STATUSES), name="status"),
        Index("ix_trip_offers_trip", "trip_id"),
        Index("ix_trip_offers_driver", "driver_id", text("sent_at DESC")),
        Index(
            "uq_trip_offers_one_pending_per_driver",
            "driver_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )
    id: Mapped[UuidPk]
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id"))
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"))
    round: Mapped[int] = mapped_column(SmallInteger)
    rank_in_round: Mapped[int] = mapped_column(SmallInteger)
    score: Mapped[decimal.Decimal] = mapped_column(Numeric(8, 4))
    pickup_distance_m: Mapped[int] = mapped_column(Integer)
    pickup_eta_s: Mapped[int | None] = mapped_column(Integer)
    driver_earning_santim: Mapped[int] = mapped_column(BigInteger)
    # D-15: offered to a larger category at the booked price.
    is_category_upgrade: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING'"))
    decline_reason: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class DriverAssignment(Base):
    __tablename__ = "driver_assignments"
    __table_args__ = (
        CheckConstraint(one_of("source", ASSIGNMENT_SOURCES), name="source"),
        CheckConstraint(
            "end_reason IS NULL OR " + one_of("end_reason", END_REASONS), name="end_reason"
        ),
        Index("ix_driver_assignments_trip", "trip_id"),
        Index(
            "uq_driver_assignments_active",
            "trip_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )
    id: Mapped[UuidPk]
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id"))
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"))
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    source: Mapped[str] = mapped_column(Text)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    assigned_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    ended_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(Text)
