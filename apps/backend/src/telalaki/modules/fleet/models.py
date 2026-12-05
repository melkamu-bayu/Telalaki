"""Vehicle categories, their per-city activation and the cargo fit matrix (DOC-09 §3, D-15).

Vehicles and their documents and photos are added with driver onboarding (M3.3).
"""

import decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import UpdatedAt, UuidPk, one_of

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
