"""Dispatch data for operations staff: a trip's offers and who has an offer now (DOC-13 §8)."""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.dispatch.models import TripOffer


@dataclass(frozen=True)
class OfferRow:
    id: uuid.UUID
    driver_id: uuid.UUID
    round: int
    rank_in_round: int
    score: float
    pickup_distance_m: int
    pickup_eta_s: int | None
    driver_earning_santim: int
    is_category_upgrade: bool
    status: str
    decline_reason: str | None
    sent_at: dt.datetime
    responded_at: dt.datetime | None


async def trip_offers(session: AsyncSession, trip_id: uuid.UUID) -> list[OfferRow]:
    rows = await session.scalars(
        select(TripOffer)
        .where(TripOffer.trip_id == trip_id)
        .order_by(TripOffer.round, TripOffer.rank_in_round, TripOffer.sent_at)
    )
    return [
        OfferRow(
            o.id, o.driver_id, o.round, o.rank_in_round, float(o.score), o.pickup_distance_m,
            o.pickup_eta_s, o.driver_earning_santim, o.is_category_upgrade, o.status,
            o.decline_reason, o.sent_at, o.responded_at,
        )
        for o in rows
    ]  # fmt: skip


async def drivers_with_offer(
    session: AsyncSession, driver_ids: list[uuid.UUID], now: dt.datetime
) -> set[uuid.UUID]:
    if not driver_ids:
        return set()
    rows = await session.scalars(
        select(TripOffer.driver_id).where(
            TripOffer.driver_id.in_(driver_ids),
            TripOffer.status == "PENDING",
            TripOffer.expires_at > now,
        )
    )
    return set(rows)
