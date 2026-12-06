"""Ratings for operations staff: a user's ratings and the period average (DOC-13 §4/§5)."""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.ratings.models import Rating


@dataclass(frozen=True)
class RatingRow:
    id: uuid.UUID
    trip_id: uuid.UUID
    rater_role: str
    rater_id: uuid.UUID
    ratee_id: uuid.UUID
    stars: int
    tags: list[str]
    comment: str | None
    is_hidden: bool
    created_at: dt.datetime


async def user_ratings(
    session: AsyncSession, user_id: uuid.UUID, *, received: bool, limit: int = 20
) -> list[RatingRow]:
    """Newest first, hidden ones included (marked)."""
    column = Rating.ratee_id if received else Rating.rater_id
    rows = await session.scalars(
        select(Rating).where(column == user_id).order_by(Rating.created_at.desc()).limit(limit)
    )
    return [
        RatingRow(
            r.id, r.trip_id, r.rater_role, r.rater_id, r.ratee_id, r.stars, list(r.tags),
            r.comment, r.is_hidden, r.created_at,
        )
        for r in rows
    ]  # fmt: skip


async def average_of_drivers(
    session: AsyncSession, trips: Select[Any], start: dt.datetime, end: dt.datetime
) -> float | None:
    """Average stars customers gave drivers in [start, end) for these trips."""
    value = await session.scalar(
        select(func.avg(Rating.stars)).where(
            Rating.rater_role == "CUSTOMER",
            Rating.is_hidden.is_(False),
            Rating.created_at >= start,
            Rating.created_at < end,
            Rating.trip_id.in_(trips),
        )
    )
    return round(float(value), 2) if value is not None else None
