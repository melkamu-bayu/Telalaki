"""Vehicle categories, per-city activation, the cargo fit matrix (DOC-09 §3, D-15) and the
drivers' vehicles with their documents and photos (FR-DRV-03)."""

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
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

VEHICLE_CLASSES = (
    "TWO_WHEELER", "PASSENGER_CAR", "SUV_WAGON", "THREE_WHEELER", "PICKUP", "TRUCK_SMALL",
    "TRUCK_MEDIUM", "TRUCK_LARGE",
)  # fmt: skip
CARGO_SPACE_TYPES = (
    "CARRIER_BOX", "TRUNK_AND_SEAT", "ENCLOSED_CABIN", "OPEN_BED", "CLOSED_BOX", "OPEN_OR_CLOSED",
)  # fmt: skip


class VehicleCategory(Base):
    __tablename__ = "vehicle_categories"
    __table_args__ = (
        CheckConstraint(one_of("vehicle_class", VEHICLE_CLASSES), name="vehicle_class"),
        CheckConstraint(one_of("cargo_space_type", CARGO_SPACE_TYPES), name="cargo_space_type"),
        CheckConstraint("max_weight_kg > 0", name="max_weight_kg"),
        CheckConstraint("max_volume_m3 > 0", name="max_volume_m3"),
        CheckConstraint("max_pieces > 0", name="max_pieces"),
        CheckConstraint("max_single_item_weight_kg > 0", name="max_single_item_weight_kg"),
    )
    id: Mapped[UuidPk]
    code: Mapped[str] = mapped_column(Text, unique=True)
    vehicle_class: Mapped[str] = mapped_column(Text)
    cargo_space_type: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)
    name_am: Mapped[str] = mapped_column(Text)
    description_en: Mapped[str | None] = mapped_column(Text)
    description_am: Mapped[str | None] = mapped_column(Text)
    icon_file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id"))
    max_weight_kg: Mapped[int] = mapped_column(Integer)
    max_volume_m3: Mapped[decimal.Decimal] = mapped_column(Numeric(6, 2))
    max_length_cm: Mapped[int] = mapped_column(Integer)
    max_width_cm: Mapped[int] = mapped_column(Integer)
    max_height_cm: Mapped[int] = mapped_column(Integer)
    max_load_height_cm: Mapped[int | None] = mapped_column(Integer)
    max_pieces: Mapped[int | None] = mapped_column(Integer)
    max_single_item_weight_kg: Mapped[int | None] = mapped_column(Integer)
    is_weather_protected: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    max_helpers: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    required_documents: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    required_photos: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    required_licence_classes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'")
    )
    sort_order: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class CityVehicleCategory(Base):
    __tablename__ = "city_vehicle_categories"
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"), primary_key=True)
    vehicle_category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicle_categories.id"), primary_key=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    updated_at: Mapped[UpdatedAt]


class VehicleCategoryCargoRule(Base):
    """Fit rule F1: may this cargo category travel in this vehicle category (FR-ADM-CFG-08)."""

    __tablename__ = "vehicle_category_cargo_rules"
    vehicle_category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicle_categories.id"), primary_key=True
    )
    cargo_category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cargo_categories.id"), primary_key=True
    )
    is_allowed: Mapped[bool] = mapped_column(Boolean)
    updated_at: Mapped[UpdatedAt]


VEHICLE_STATUSES = ("PENDING", "APPROVED", "REJECTED", "SUSPENDED", "RETIRED")
VEHICLE_DOC_TYPES = ("LIBRE", "INSURANCE", "INSPECTION", "OWNER_AUTHORISATION", "OTHER")
DOCUMENT_STATUSES = ("PENDING", "APPROVED", "REJECTED", "EXPIRED", "SUPERSEDED")
PHOTO_ANGLES = (
    "FRONT", "BACK", "LEFT", "RIGHT", "CARGO_AREA", "CARRIER_BOX", "TRUNK", "INTERIOR_SEATS_FOLDED",
)  # fmt: skip


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint("year BETWEEN 1970 AND 2100", name="year"),
        CheckConstraint("capacity_kg > 0", name="capacity_kg"),
        CheckConstraint("cargo_length_cm > 0", name="cargo_length_cm"),
        CheckConstraint("cargo_width_cm > 0", name="cargo_width_cm"),
        CheckConstraint("cargo_height_cm > 0", name="cargo_height_cm"),
        CheckConstraint(one_of("status", VEHICLE_STATUSES), name="status"),
        Index(
            "ux_vehicles_plate_active",
            "plate_region",
            "plate_code",
            "plate_number",
            unique=True,
            postgresql_where=text("status IN ('PENDING','APPROVED','SUSPENDED')"),
        ),
        Index("ix_vehicles_driver", "driver_id"),
    )
    id: Mapped[UuidPk]
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"))
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicle_categories.id"))
    make: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    year: Mapped[int | None] = mapped_column(SmallInteger)
    colour: Mapped[str] = mapped_column(Text)
    plate_region: Mapped[str] = mapped_column(Text)
    plate_code: Mapped[str] = mapped_column(Text)
    plate_number: Mapped[str] = mapped_column(Text)
    owner_name: Mapped[str] = mapped_column(Text)
    owner_is_driver: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    capacity_kg: Mapped[int] = mapped_column(Integer)
    cargo_length_cm: Mapped[int] = mapped_column(Integer)
    cargo_width_cm: Mapped[int] = mapped_column(Integer)
    cargo_height_cm: Mapped[int] = mapped_column(Integer)
    has_weather_cover: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING'"))
    status_reason: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    approved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class VehicleDocument(Base):
    __tablename__ = "vehicle_documents"
    __table_args__ = (
        CheckConstraint(one_of("doc_type", VEHICLE_DOC_TYPES), name="doc_type"),
        CheckConstraint(one_of("status", DOCUMENT_STATUSES), name="status"),
        Index(
            "ix_vehicle_documents_expiry",
            "expires_on",
            postgresql_where=text("status = 'APPROVED'"),
        ),
        Index("ix_vehicle_documents_vehicle", "vehicle_id", "doc_type"),
    )
    id: Mapped[UuidPk]
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    doc_type: Mapped[str] = mapped_column(Text)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("files.id"))
    document_number: Mapped[str | None] = mapped_column(Text)
    expires_on: Mapped[dt.date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING'"))
    rejection_code: Mapped[str | None] = mapped_column(Text)
    rejection_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class VehiclePhoto(Base):
    __tablename__ = "vehicle_photos"
    __table_args__ = (
        CheckConstraint(one_of("angle", PHOTO_ANGLES), name="angle"),
        UniqueConstraint("vehicle_id", "angle"),
    )
    id: Mapped[UuidPk]
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    angle: Mapped[str] = mapped_column(Text)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("files.id"))
    created_at: Mapped[CreatedAt]
