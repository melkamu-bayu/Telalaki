"""Ratings (DOC-09 §3, FR-CUS-23, FR-DRV-20, FR-SYS-11)."""

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UuidPk, one_of

RATER_ROLES = ("CUSTOMER", "DRIVER")


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (
        UniqueConstraint("trip_id", "rater_role"),
        CheckConstraint(one_of("rater_role", RATER_ROLES), name="rater_role"),
        CheckConstraint("stars BETWEEN 1 AND 5", name="stars"),
        CheckConstraint("char_length(comment) <= 500", name="comment"),
        Index("ix_ratings_ratee", "ratee_id", text("created_at DESC")),
    )
    id: Mapped[UuidPk]
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id"))
    rater_role: Mapped[str] = mapped_column(Text)
    rater_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    ratee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    stars: Mapped[int] = mapped_column(SmallInteger)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    comment: Mapped[str | None] = mapped_column(Text)
    is_hidden: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[CreatedAt]
