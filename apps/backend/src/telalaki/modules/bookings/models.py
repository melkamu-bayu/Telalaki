"""Bookings (DOC-09 §3, DOC-15 §3): trips, their stops, goods declaration and item lines,
booking photos and the status history."""

import datetime as dt
import uuid
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

TRIP_STATUSES = (
    "SEARCHING", "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT",
    "ARRIVED_AT_DROPOFF", "DELIVERED", "COMPLETED", "CANCELLED", "NO_DRIVER_FOUND",
    "DELIVERY_FAILED", "RETURNING", "RETURNED",
)  # fmt: skip
TERMINAL_STATUSES = ("COMPLETED", "CANCELLED", "NO_DRIVER_FOUND", "RETURNED")
# FR-CUS-14: a customer has at most one trip in these statuses.
ACTIVE_STATUSES = (
    "SEARCHING", "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT",
    "ARRIVED_AT_DROPOFF", "DELIVERY_FAILED", "RETURNING",
)  # fmt: skip
ACTORS = ("CUSTOMER", "DRIVER", "ADMIN", "SYSTEM")
PAYMENT_METHODS = ("CASH", "DIGITAL")
PAYMENT_STATUSES = (
    "NOT_DUE", "PENDING", "PAID", "FAILED", "REFUNDED", "PARTIALLY_REFUNDED", "WAIVED",
)  # fmt: skip
STOP_TYPES = ("PICKUP", "DROPOFF", "RETURN")
PHOTO_STAGES = ("BOOKING", "PICKUP", "DELIVERY", "INCIDENT")
SIZE_PRESETS = ("ENVELOPE", "SMALL_BOX", "MEDIUM_BOX", "LARGE_BOX")


def _in(values: tuple[str, ...]) -> str:
    return ",".join(f"'{v}'" for v in values)


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (
        CheckConstraint(one_of("status", TRIP_STATUSES), name="status"),
        CheckConstraint(
            f"cancelled_by IS NULL OR cancelled_by IN ({_in(ACTORS)})", name="cancelled_by"
        ),
        CheckConstraint(one_of("payment_method", PAYMENT_METHODS), name="payment_method"),
        CheckConstraint(one_of("payment_status", PAYMENT_STATUSES), name="payment_status"),
        CheckConstraint(
            "customer_order_reference IS NULL"
            " OR customer_order_reference ~ '^[A-Za-z0-9 _/#-]{1,64}$'",
            name="customer_order_reference",
        ),
        CheckConstraint("helpers_count >= 0", name="helpers_count"),
        CheckConstraint("quoted_total_santim >= 0", name="quoted_total_santim"),
        CheckConstraint("prior_balance_santim >= 0", name="prior_balance_santim"),
        Index("ix_trips_customer", "customer_id", text("requested_at DESC")),
        Index("ix_trips_driver", "driver_id", text("requested_at DESC")),
        Index(
            "ix_trips_status",
            "status",
            postgresql_where=text(f"status NOT IN ({_in(TERMINAL_STATUSES)})"),
        ),
        Index("ix_trips_city_requested", "city_id", text("requested_at DESC")),
        Index(
            "ix_trips_order_reference",
            "customer_order_reference",
            postgresql_where=text("customer_order_reference IS NOT NULL"),
        ),
        Index(
            "ix_trips_payment_pending",
            "customer_id",
            postgresql_where=text("payment_status IN ('PENDING','FAILED')"),
        ),
        Index(
            "uq_trips_one_active_per_customer",
            "customer_id",
            unique=True,
            postgresql_where=text(f"status IN ({_in(ACTIVE_STATUSES)})"),
        ),
    )
    id: Mapped[UuidPk]
    reference: Mapped[str] = mapped_column(Text, unique=True)  # TL-261205-00042
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.user_id"))
    driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("drivers.user_id"))
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vehicles.id"))
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    vehicle_category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicle_categories.id"))
    service_type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("service_types.id"))
    quote_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quotes.id"), unique=True)
    customer_order_reference: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    cancelled_by: Mapped[str | None] = mapped_column(Text)
    cancel_reason_code: Mapped[str | None] = mapped_column(Text)
    cancel_reason_note: Mapped[str | None] = mapped_column(Text)
    payment_method: Mapped[str] = mapped_column(Text)
    payment_status: Mapped[str] = mapped_column(Text, server_default=text("'NOT_DUE'"))
    receiver_name: Mapped[str] = mapped_column(Text)
    receiver_phone: Mapped[str] = mapped_column(Text)
    delivery_code_hash: Mapped[str] = mapped_column(Text)  # HMAC, for verification
    delivery_code_encrypted: Mapped[str] = mapped_column(Text)  # shown to the customer
    delivery_code_attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    tracking_token_hash: Mapped[str] = mapped_column(Text, unique=True)
    helpers_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    floors_pickup: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    floors_dropoff: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    fit_override_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    fit_override_reason: Mapped[str | None] = mapped_column(Text)
    promotion_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    quoted_total_santim: Mapped[int] = mapped_column(BigInteger)
    waiting_fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    adjustment_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    cancellation_fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    # When the driver said they would reach the pickup, fixed at assignment: a driver more than
    # 10 min later than this waives the customer's cancellation fee (DOC-16 §7 C2).
    pickup_eta_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    # An unpaid cancellation fee carried onto this cash trip and collected with it (DOC-16 §7).
    prior_balance_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    discount_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    final_fare_santim: Mapped[int | None] = mapped_column(BigInteger)
    final_total_santim: Mapped[int | None] = mapped_column(BigInteger)
    commission_santim: Mapped[int | None] = mapped_column(BigInteger)
    driver_earning_santim: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'ETB'"))
    requested_at: Mapped[CreatedAt]
    assigned_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    arrived_pickup_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    loading_started_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    picked_up_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    arrived_dropoff_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    matching_round: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class TripStop(Base):
    __tablename__ = "trip_stops"
    __table_args__ = (
        UniqueConstraint("trip_id", "sequence"),
        CheckConstraint(one_of("stop_type", STOP_TYPES), name="stop_type"),
        Index("ix_trip_stops_location", "location", postgresql_using="gist"),
    )
    id: Mapped[UuidPk]
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    stop_type: Mapped[str] = mapped_column(Text)
    sequence: Mapped[int] = mapped_column(SmallInteger)
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    address_text: Mapped[str] = mapped_column(Text)
    landmark_note: Mapped[str | None] = mapped_column(Text)
    contact_name: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(Text)
    google_place_id: Mapped[str | None] = mapped_column(Text)


class TripCargo(Base):
    """Booking-level goods declaration (1:1 with the trip)."""

    __tablename__ = "trip_cargo"
    __table_args__ = (
        CheckConstraint("char_length(description) <= 500", name="description"),
        CheckConstraint("total_weight_g BETWEEN 1 AND 40000000", name="total_weight_g"),
        CheckConstraint("total_pieces >= 1", name="total_pieces"),
        CheckConstraint(
            "declared_value_santim BETWEEN 0 AND 20000000", name="declared_value_santim"
        ),  # max 200,000 ETB (Q-05)
        CheckConstraint("prohibited_goods_declared = TRUE", name="prohibited_goods_declared"),
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    description: Mapped[str | None] = mapped_column(Text)
    total_weight_g: Mapped[int] = mapped_column(BigInteger)
    total_pieces: Mapped[int] = mapped_column(Integer)
    declared_value_santim: Mapped[int | None] = mapped_column(BigInteger)
    prohibited_goods_declared: Mapped[bool] = mapped_column(Boolean)


class TripItem(Base):
    __tablename__ = "trip_items"
    __table_args__ = (
        UniqueConstraint("trip_id", "line_no"),
        CheckConstraint("line_no BETWEEN 1 AND 20", name="line_no"),
        CheckConstraint("char_length(description) BETWEEN 2 AND 120", name="description"),
        CheckConstraint("quantity BETWEEN 1 AND 999", name="quantity"),
        CheckConstraint("weight_per_piece_g BETWEEN 1 AND 40000000", name="weight_per_piece_g"),
        CheckConstraint(
            f"size_preset IS NULL OR size_preset IN ({_in(SIZE_PRESETS)})", name="size_preset"
        ),
        CheckConstraint("length_cm BETWEEN 1 AND 2000", name="length_cm"),
        CheckConstraint("width_cm BETWEEN 1 AND 2000", name="width_cm"),
        CheckConstraint("height_cm BETWEEN 1 AND 2000", name="height_cm"),
        CheckConstraint(
            "(length_cm IS NULL) = (width_cm IS NULL) AND (width_cm IS NULL) = (height_cm IS NULL)",
            name="dimensions",
        ),
        CheckConstraint(
            "size_preset IS NOT NULL OR length_cm IS NOT NULL OR weight_per_piece_g <= 500",
            name="size_given",
        ),
        Index("ix_trip_items_trip", "trip_id"),
    )
    id: Mapped[UuidPk]
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    line_no: Mapped[int] = mapped_column(SmallInteger)
    cargo_category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cargo_categories.id"))
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer)
    weight_per_piece_g: Mapped[int] = mapped_column(Integer)
    size_preset: Mapped[str | None] = mapped_column(Text)
    length_cm: Mapped[int | None] = mapped_column(Integer)
    width_cm: Mapped[int | None] = mapped_column(Integer)
    height_cm: Mapped[int | None] = mapped_column(Integer)
    is_fragile: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    keep_upright: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    keep_dry: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    two_person_lift: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class TripCargoPhoto(Base):
    __tablename__ = "trip_cargo_photos"
    __table_args__ = (CheckConstraint(one_of("stage", PHOTO_STAGES), name="stage"),)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("files.id"), primary_key=True)
    stage: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[CreatedAt]


class TripStatusHistory(Base):
    __tablename__ = "trip_status_history"
    __table_args__ = (
        UniqueConstraint("trip_id", "idempotency_key"),
        CheckConstraint(one_of("actor_type", ACTORS), name="actor_type"),
        Index("ix_trip_status_history_trip", "trip_id", "created_at"),
    )
    id: Mapped[UuidPk]
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id"))
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str] = mapped_column(Text)
    actor_type: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reason_code: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    client_time: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


PROOF_TYPES = ("PICKUP", "DELIVERY", "RETURN")
PROOF_METHODS = ("DELIVERY_CODE", "ADMIN_OVERRIDE", "PHOTO_ONLY")


class TripProof(Base):
    """Proof of pickup and of delivery (FR-DRV-10/11, DOC-15 §10): when, where (and how far
    from the stop), by which method; photos are in ``trip_cargo_photos``."""

    __tablename__ = "trip_proofs"
    __table_args__ = (
        UniqueConstraint("trip_id", "proof_type"),
        CheckConstraint(one_of("proof_type", PROOF_TYPES), name="proof_type"),
        CheckConstraint(one_of("method", PROOF_METHODS), name="method"),
    )
    id: Mapped[UuidPk]
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id"))
    proof_type: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    receiver_name: Mapped[str | None] = mapped_column(Text)
    signature_file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id"))
    location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    distance_to_stop_m: Mapped[int | None] = mapped_column(Integer)
    override_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    override_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
