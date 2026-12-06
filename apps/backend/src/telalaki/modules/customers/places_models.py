"""Saved places (FR-CUS-02, DOC-09 §4): as in the reference schema, plus ``updated_at``."""

import uuid
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

PLACE_TYPES = ("HOME", "WORK", "SHOP", "WAREHOUSE", "OTHER")


class SavedPlace(Base):
    __tablename__ = "saved_places"
    __table_args__ = (
        CheckConstraint("char_length(label) BETWEEN 1 AND 40", name="label"),
        CheckConstraint(one_of("place_type", PLACE_TYPES), name="place_type"),
        CheckConstraint("char_length(address_text) BETWEEN 1 AND 300", name="address_text"),
        CheckConstraint("char_length(landmark_note) <= 200", name="landmark_note"),
        Index("ix_saved_places_customer", "customer_id", "created_at"),
    )
    id: Mapped[UuidPk]
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.user_id", ondelete="CASCADE")
    )
    label: Mapped[str] = mapped_column(Text)
    place_type: Mapped[str] = mapped_column(Text, server_default=text("'OTHER'"))
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    address_text: Mapped[str] = mapped_column(Text)
    landmark_note: Mapped[str | None] = mapped_column(Text)
    contact_name: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(Text)
    google_place_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
