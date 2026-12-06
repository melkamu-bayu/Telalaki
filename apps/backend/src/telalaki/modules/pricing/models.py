"""Pricing (DOC-09 §3, DOC-16): versioned rule sets with their price rules, service-type
adjustments and approved fee items, and commission rules."""

import datetime as dt
import decimal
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
    Numeric,
    SmallInteger,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UuidPk, one_of

RULE_SET_STATUSES = ("DRAFT", "SCHEDULED", "ACTIVE", "RETIRED")


class PriceRuleSet(Base):
    __tablename__ = "price_rule_sets"
    __table_args__ = (
        UniqueConstraint("city_id", "version"),
        CheckConstraint(one_of("status", RULE_SET_STATUSES), name="status"),
        CheckConstraint("version > 0", name="version"),
        Index(
            "uq_price_rule_sets_active_city",
            "city_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
    )
    id: Mapped[UuidPk]
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default=text("'DRAFT'"))
    effective_from: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    effective_to: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    # D-16 / ADR-017: refused for publishing and quoting in production while true.
    is_placeholder: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))  # NULL: seed
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    created_at: Mapped[CreatedAt]
    # Maker-checker (M4.4): everyone who created or changed the draft; none may publish it.
    editors: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), server_default=text("'{}'")
    )
    lock_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    published_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    published_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    approval_reason: Mapped[str | None] = mapped_column(Text)


class PriceRule(Base):
    __tablename__ = "price_rules"
    __table_args__ = (UniqueConstraint("rule_set_id", "vehicle_category_id"),)
    id: Mapped[UuidPk]
    rule_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("price_rule_sets.id", ondelete="CASCADE")
    )
    vehicle_category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicle_categories.id"))
    base_fare_santim: Mapped[int] = mapped_column(BigInteger)
    included_km: Mapped[decimal.Decimal] = mapped_column(Numeric(6, 2), server_default=text("0"))
    per_km_santim: Mapped[int] = mapped_column(BigInteger)
    per_minute_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    minimum_fare_santim: Mapped[int] = mapped_column(BigInteger)
    included_weight_kg: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    per_extra_kg_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    oversize_threshold_cm: Mapped[int | None] = mapped_column(Integer)
    oversize_item_fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    handling_fees: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    waiting_per_minute_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    helper_fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    floor_fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    night_surcharge_bps: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    night_start: Mapped[dt.time | None] = mapped_column(Time)
    night_end: Mapped[dt.time | None] = mapped_column(Time)
    rounding_santim: Mapped[int] = mapped_column(Integer, server_default=text("100"))


class PriceServiceAdjustment(Base):
    __tablename__ = "price_service_adjustments"
    rule_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("price_rule_sets.id", ondelete="CASCADE"), primary_key=True
    )
    service_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_types.id"), primary_key=True
    )
    adjustment_bps: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    free_wait_pickup_min: Mapped[int] = mapped_column(SmallInteger)
    free_wait_dropoff_min: Mapped[int] = mapped_column(SmallInteger)


class PriceFeeItem(Base):
    __tablename__ = "price_fee_items"
    __table_args__ = (UniqueConstraint("rule_set_id", "code"),)
    id: Mapped[UuidPk]
    rule_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("price_rule_sets.id", ondelete="CASCADE")
    )
    code: Mapped[str] = mapped_column(Text)
    label_en: Mapped[str] = mapped_column(Text)
    label_am: Mapped[str] = mapped_column(Text)
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    vehicle_category_ids: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(UUID(as_uuid=True)))
    service_type_ids: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(UUID(as_uuid=True)))
    commission_applicable: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class CommissionRule(Base):
    __tablename__ = "commission_rules"
    __table_args__ = (Index("ix_commission_rules_city", "city_id", "effective_from"),)
    id: Mapped[UuidPk]
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    vehicle_category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicle_categories.id")
    )  # NULL = city default
    commission_bps: Mapped[int] = mapped_column(Integer)
    service_fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    effective_from: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    effective_to: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))  # NULL: seed
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    created_at: Mapped[CreatedAt]


CANCELLATION_SCENARIOS = ("CUSTOMER_AFTER_GRACE", "CUSTOMER_AFTER_ARRIVAL", "CUSTOMER_NO_SHOW")


class CancellationFeeRule(Base):
    """DOC-16 §7 customer cancellation fees per city (and optionally vehicle category)."""

    __tablename__ = "cancellation_fee_rules"
    __table_args__ = (
        CheckConstraint(one_of("scenario", CANCELLATION_SCENARIOS), name="scenario"),
        CheckConstraint("grace_seconds >= 0", name="grace_seconds"),
        CheckConstraint("fee_santim >= 0", name="fee_santim"),
        CheckConstraint("fee_bps_of_fare BETWEEN 0 AND 10000", name="fee_bps_of_fare"),
        Index("ix_cancellation_fee_rules_city", "city_id", "scenario", "effective_from"),
    )
    id: Mapped[UuidPk]
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    vehicle_category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vehicle_categories.id")
    )  # NULL = city default
    scenario: Mapped[str] = mapped_column(Text)
    grace_seconds: Mapped[int] = mapped_column(Integer, server_default=text("120"))
    fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    fee_bps_of_fare: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    effective_from: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    effective_to: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


DISTANCE_SOURCES = ("ROUTES", "ESTIMATED")


class Quote(Base):
    """One priced option for one vehicle category (API-037). Customer addresses are personal
    data: quotes are purged by the retention job (FR-SYS-07)."""

    __tablename__ = "quotes"
    __table_args__ = (
        Index("ix_quotes_customer", "customer_id", "created_at"),
        CheckConstraint("total_weight_g > 0", name="total_weight_g"),
        CheckConstraint("total_pieces > 0", name="total_pieces"),
        CheckConstraint("helpers_count >= 0", name="helpers_count"),
        CheckConstraint("floors_pickup BETWEEN 0 AND 50", name="floors_pickup"),
        CheckConstraint("floors_dropoff BETWEEN 0 AND 50", name="floors_dropoff"),
        CheckConstraint("total_santim >= 0", name="total_santim"),
        CheckConstraint(one_of("distance_source", DISTANCE_SOURCES), name="distance_source"),
    )
    id: Mapped[UuidPk]
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.user_id"))
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    vehicle_category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicle_categories.id"))
    rule_set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("price_rule_sets.id"))
    commission_rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("commission_rules.id"))
    pickup_location: Mapped[object] = mapped_column(
        Geography("POINT", srid=4326, spatial_index=False), nullable=False
    )
    dropoff_location: Mapped[object] = mapped_column(
        Geography("POINT", srid=4326, spatial_index=False), nullable=False
    )
    pickup_address: Mapped[dict[str, Any]] = mapped_column(JSONB)
    dropoff_address: Mapped[dict[str, Any]] = mapped_column(JSONB)
    route_distance_m: Mapped[int] = mapped_column(Integer)
    route_duration_s: Mapped[int] = mapped_column(Integer)
    route_polyline: Mapped[str | None] = mapped_column(Text)
    distance_source: Mapped[str] = mapped_column(Text)
    service_type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("service_types.id"))
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    total_weight_g: Mapped[int] = mapped_column(BigInteger)
    total_pieces: Mapped[int] = mapped_column(Integer)
    helpers_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    floors_pickup: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    floors_dropoff: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    fill_factor: Mapped[decimal.Decimal] = mapped_column(Numeric(3, 2))
    promotion_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB)
    subtotal_santim: Mapped[int] = mapped_column(BigInteger)
    discount_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    service_fee_santim: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    total_santim: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'ETB'"))
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    used_by_trip_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trips.id", use_alter=True)
    )
    created_at: Mapped[CreatedAt]
