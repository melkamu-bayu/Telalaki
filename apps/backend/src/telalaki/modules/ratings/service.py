"""Ratings (FR-CUS-23, FR-DRV-20, FR-SYS-11, DOC-15 §19).

One rating per trip and side (the database enforces it). The ratee's displayed average is
the mean of their last 100 visible ratings [BASELINE], recomputed on every new rating so the
apps always show the current value; performance thresholds use the last 50.
"""

import decimal
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.ids import uuid7
from telalaki.modules.customers.api import set_customer_rating
from telalaki.modules.drivers.api import set_driver_rating
from telalaki.modules.ratings.models import Rating

DISPLAY_WINDOW = 100  # FR-SYS-11 [BASELINE]
PERFORMANCE_WINDOW = 50  # DOC-15 §19 [BASELINE]

# DOC-11 CS-17: what the customer may say about the driver.
DRIVER_TAGS = frozenset(
    {"ON_TIME", "CAREFUL_WITH_GOODS", "POLITE", "LATE", "RUDE", "DAMAGED_GOODS", "OVERCHARGED"}
)
# What the driver may say about the customer (DS-20 lists no tags; proposed set).
CUSTOMER_TAGS = frozenset(
    {"READY_ON_TIME", "GOODS_AS_DESCRIBED", "POLITE", "KEPT_WAITING",
     "GOODS_NOT_AS_DESCRIBED", "RUDE"}
)  # fmt: skip


def already_rated() -> AppError:
    return AppError(409, "ALREADY_RATED", "You have already rated this trip")


def invalid_tags(allowed: frozenset[str]) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[
            {
                "field": "tags",
                "code": "invalid",
                "message": "Choose from: " + ", ".join(sorted(allowed)),
            }
        ],
    )


@dataclass(frozen=True)
class RatingView:
    stars: int
    tags: list[str]
    comment: str | None


async def record(
    session: AsyncSession,
    *,
    trip_id: uuid.UUID,
    rater_role: str,
    rater_id: uuid.UUID,
    ratee_id: uuid.UUID,
    stars: int,
    tags: list[str],
    comment: str | None,
) -> None:
    """Store the rating and refresh the ratee's average (the caller commits)."""
    allowed = DRIVER_TAGS if rater_role == "CUSTOMER" else CUSTOMER_TAGS
    if not set(tags) <= allowed or len(set(tags)) != len(tags):
        raise invalid_tags(allowed)
    inserted = await session.scalar(
        insert(Rating)
        .values(
            id=uuid7(),
            trip_id=trip_id,
            rater_role=rater_role,
            rater_id=rater_id,
            ratee_id=ratee_id,
            stars=stars,
            tags=tags,
            comment=comment,
        )
        .on_conflict_do_nothing(index_elements=["trip_id", "rater_role"])
        .returning(Rating.id)
    )
    if inserted is None:
        raise already_rated()
    await refresh_average(session, ratee_id, "DRIVER" if rater_role == "CUSTOMER" else "CUSTOMER")


async def average(
    session: AsyncSession, ratee_id: uuid.UUID, last: int
) -> tuple[decimal.Decimal | None, int]:
    """Mean of the ratee's last ``last`` visible ratings, and how many there were."""
    recent = (
        select(Rating.stars)
        .where(Rating.ratee_id == ratee_id, Rating.is_hidden.is_(False))
        .order_by(Rating.created_at.desc())
        .limit(last)
        .subquery()
    )
    mean, count = (await session.execute(select(func.avg(recent.c.stars), func.count()))).one()
    if not count:
        return None, 0
    return decimal.Decimal(mean).quantize(decimal.Decimal("0.01")), int(count)


async def refresh_average(session: AsyncSession, ratee_id: uuid.UUID, ratee_role: str) -> None:
    mean, _ = await average(session, ratee_id, DISPLAY_WINDOW)
    total = await session.scalar(
        select(func.count()).where(Rating.ratee_id == ratee_id, Rating.is_hidden.is_(False))
    )
    if ratee_role == "DRIVER":
        await set_driver_rating(session, ratee_id, mean, total or 0)
    else:
        await set_customer_rating(session, ratee_id, mean, total or 0)


async def rating_of(
    session: AsyncSession, trip_id: uuid.UUID, rater_role: str
) -> RatingView | None:
    row = await session.scalar(
        select(Rating).where(Rating.trip_id == trip_id, Rating.rater_role == rater_role)
    )
    return None if row is None else RatingView(row.stars, list(row.tags), row.comment)


async def rated_trip_ids(
    session: AsyncSession, trip_ids: list[uuid.UUID], rater_role: str
) -> set[uuid.UUID]:
    if not trip_ids:
        return set()
    rows = await session.scalars(
        select(Rating.trip_id).where(Rating.trip_id.in_(trip_ids), Rating.rater_role == rater_role)
    )
    return set(rows)


async def set_hidden(session: AsyncSession, rating_id: uuid.UUID, hidden: bool) -> Rating | None:
    """Moderation (API-314): a hidden rating leaves the ratee's average."""
    row = await session.get(Rating, rating_id, with_for_update=True)
    if row is None:
        return None
    row.is_hidden = hidden
    await session.flush()
    await refresh_average(
        session, row.ratee_id, "DRIVER" if row.rater_role == "CUSTOMER" else "CUSTOMER"
    )
    return row
