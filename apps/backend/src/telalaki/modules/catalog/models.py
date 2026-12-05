"""Catalog reference data (DOC-09 §3): languages, countries, cities, service areas, cargo
categories, service types and system settings."""

import decimal
import uuid

from geoalchemy2 import Geography
from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of


class Language(Base):
    __tablename__ = "languages"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    native_name: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Country(Base):
    __tablename__ = "countries"
    code: Mapped[str] = mapped_column(CHAR(2), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(CHAR(3))
    phone_prefix: Mapped[str] = mapped_column(Text)
    phone_regex: Mapped[str] = mapped_column(Text)
    default_language: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    timezone: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class City(Base):
    __tablename__ = "cities"
    __table_args__ = (UniqueConstraint("country_code", "name_en"),)
    id: Mapped[UuidPk]
    country_code: Mapped[str] = mapped_column(ForeignKey("countries.code"))
    name_en: Mapped[str] = mapped_column(Text)
    name_am: Mapped[str] = mapped_column(Text)
    center: Mapped[object] = mapped_column(
        Geography("POINT", srid=4326, spatial_index=False), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class SystemSetting(Base):
    """Typed key/value business configuration (DOC-09 §3, DOC-13 §11, FR-SYS-14)."""

    __tablename__ = "system_settings"
    __table_args__ = (
        CheckConstraint(
            one_of("value_type", ("int", "decimal", "bool", "string", "json", "duration")),
            name="value_type",
        ),
    )
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[object] = mapped_column(JSONB)
    value_type: Mapped[str] = mapped_column(Text)
    min_value: Mapped[decimal.Decimal | None] = mapped_column(Numeric)
    max_value: Mapped[decimal.Decimal | None] = mapped_column(Numeric)
    description: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column()  # admin_users.id
    updated_at: Mapped[UpdatedAt]


class ServiceArea(Base):
    """Operating area of a city (FR-CUS-04). Pickup and drop-off must lie inside an active one."""

    __tablename__ = "service_areas"
    __table_args__ = (Index("ix_service_areas_boundary", "boundary", postgresql_using="gist"),)
    id: Mapped[UuidPk]
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    name: Mapped[str] = mapped_column(Text)
    boundary: Mapped[object] = mapped_column(
        Geography("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class CargoCategory(Base):
    """What is being sent (FR-CUS-05/06). Prohibited entries are shown for education only."""

    __tablename__ = "cargo_categories"
    __table_args__ = (CheckConstraint("surcharge_bps BETWEEN 0 AND 10000", name="surcharge_bps"),)
    id: Mapped[UuidPk]
    code: Mapped[str] = mapped_column(Text, unique=True)
    name_en: Mapped[str] = mapped_column(Text)
    name_am: Mapped[str] = mapped_column(Text)
    description_en: Mapped[str | None] = mapped_column(Text)
    description_am: Mapped[str | None] = mapped_column(Text)
    surcharge_bps: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    suggests_helpers: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    requires_dimensions: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    requires_photo: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    is_prohibited: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class ServiceType(Base):
    """The customer's entry point, "What are you sending?" (D-14, FR-CUS-31). Defaults only."""

    __tablename__ = "service_types"
    id: Mapped[UuidPk]
    code: Mapped[str] = mapped_column(Text, unique=True)
    name_en: Mapped[str] = mapped_column(Text)
    name_am: Mapped[str] = mapped_column(Text)
    description_en: Mapped[str | None] = mapped_column(Text)
    description_am: Mapped[str | None] = mapped_column(Text)
    icon_file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id"))
    default_cargo_category_codes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'")
    )
    size_presets: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    offers_helpers: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    has_loading_step: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    stuck_alert_minutes: Mapped[dict[str, int]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    sort_order: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class CityServiceType(Base):
    __tablename__ = "city_service_types"
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"), primary_key=True)
    service_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_types.id"), primary_key=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
