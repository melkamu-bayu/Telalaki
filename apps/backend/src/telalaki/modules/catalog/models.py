"""Catalog reference tables needed by identity (DOC-09 §3)."""

from geoalchemy2 import Geography
from sqlalchemy import CHAR, Boolean, ForeignKey, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import UuidPk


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
