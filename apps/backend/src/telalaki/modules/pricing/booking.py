"""What a booking takes from its quote (DOC-10 §10.3: everything but the receiver, payment
method, order reference and goods declaration comes from the quote)."""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.pricing.models import Quote


@dataclass(frozen=True)
class QuotedPlace:
    lat: float
    lng: float
    address_text: str
    landmark_note: str | None
    google_place_id: str | None


@dataclass(frozen=True)
class QuoteForBooking:
    id: uuid.UUID
    customer_id: uuid.UUID
    city_id: uuid.UUID
    vehicle_category_id: uuid.UUID
    service_type_id: uuid.UUID
    pickup: QuotedPlace
    dropoff: QuotedPlace
    items: list[dict[str, Any]]
    total_weight_g: int
    total_pieces: int
    helpers_count: int
    floors_pickup: int
    floors_dropoff: int
    total_santim: int
    driver_earning_santim: int
    route_distance_m: int
    promotion_id: uuid.UUID | None
    expires_at: dt.datetime
    used_by_trip_id: uuid.UUID | None


def _place(address: dict[str, Any], lat: float, lng: float) -> QuotedPlace:
    return QuotedPlace(
        lat=lat,
        lng=lng,
        address_text=address["address_text"],
        landmark_note=address.get("landmark_note"),
        google_place_id=address.get("google_place_id"),
    )


async def quote_for_booking(
    session: AsyncSession, quote_id: uuid.UUID, customer_id: uuid.UUID
) -> QuoteForBooking | None:
    """The customer's own quote, locked until the end of the transaction (one booking per
    quote). Another customer's quote is reported as missing."""
    pickup = func.geometry(Quote.pickup_location)
    dropoff = func.geometry(Quote.dropoff_location)
    row = (
        await session.execute(
            select(
                Quote,
                func.ST_Y(pickup),
                func.ST_X(pickup),
                func.ST_Y(dropoff),
                func.ST_X(dropoff),
            )
            .where(Quote.id == quote_id, Quote.customer_id == customer_id)
            .with_for_update(of=Quote)
        )
    ).first()
    if row is None:
        return None
    q, plat, plng, dlat, dlng = row
    return QuoteForBooking(
        id=q.id,
        customer_id=q.customer_id,
        city_id=q.city_id,
        vehicle_category_id=q.vehicle_category_id,
        service_type_id=q.service_type_id,
        pickup=_place(q.pickup_address, plat, plng),
        dropoff=_place(q.dropoff_address, dlat, dlng),
        items=list(q.items),
        total_weight_g=q.total_weight_g,
        total_pieces=q.total_pieces,
        helpers_count=q.helpers_count,
        floors_pickup=q.floors_pickup,
        floors_dropoff=q.floors_dropoff,
        total_santim=q.total_santim,
        driver_earning_santim=int(q.breakdown["driver_earning"]),
        route_distance_m=q.route_distance_m,
        promotion_id=q.promotion_id,
        expires_at=q.expires_at,
        used_by_trip_id=q.used_by_trip_id,
    )


async def mark_quote_used(session: AsyncSession, quote_id: uuid.UUID, trip_id: uuid.UUID) -> None:
    quote = await session.get(Quote, quote_id)
    if quote is None:  # pragma: no cover - locked by quote_for_booking in this transaction
        raise RuntimeError("quote vanished")
    quote.used_by_trip_id = trip_id


async def quoted_driver_earning(session: AsyncSession, quote_id: uuid.UUID) -> int:
    """The driver's net earning in the quote's breakdown (shown on offers, FR-DRV-07)."""
    breakdown = await session.scalar(select(Quote.breakdown).where(Quote.id == quote_id))
    if breakdown is None:
        raise LookupError(f"quote {quote_id} not found")
    return int(breakdown["driver_earning"])


@dataclass(frozen=True)
class Settlement:
    """The quote's locked money at completion (DOC-16 §3, §11). ``platform_revenue`` is
    K + S + rounding; the identity T = E + platform_revenue - P always holds."""

    fare: int  # F
    service_fee: int  # S
    discount: int  # P
    total: int  # T
    commission: int  # K
    driver_earning: int  # E = F - K
    platform_revenue: int


async def settlement_for_quote(session: AsyncSession, quote_id: uuid.UUID) -> Settlement:
    q = await session.get(Quote, quote_id)
    if q is None:
        raise LookupError(f"quote {quote_id} not found")
    b = q.breakdown
    s = Settlement(
        fare=int(b["fare"]),
        service_fee=q.service_fee_santim,
        discount=q.discount_santim,
        total=q.total_santim,
        commission=int(b["commission"]),
        driver_earning=int(b["driver_earning"]),
        platform_revenue=int(b["platform_revenue"]),
    )
    if s.total != s.driver_earning + s.platform_revenue - s.discount:
        raise RuntimeError(f"quote {quote_id} breakdown does not add up to its total")
    if s.driver_earning != s.fare - s.commission:
        raise RuntimeError(f"quote {quote_id} driver earning is not fare minus commission")
    return s
