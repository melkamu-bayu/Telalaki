"""Driver-facing trip summaries: job history (API-078) and earnings (API-083, FR-DRV-17)."""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.bookings.models import Trip, TripStop


@dataclass(frozen=True)
class JobSummary:
    id: uuid.UUID
    reference: str
    status: str
    pickup_area: str
    dropoff_area: str
    completed_at: dt.datetime | None
    driver_earning_santim: int | None


async def job_summaries(
    session: AsyncSession, trip_ids: list[uuid.UUID]
) -> dict[uuid.UUID, JobSummary]:
    if not trip_ids:
        return {}
    trips = {t.id: t for t in await session.scalars(select(Trip).where(Trip.id.in_(trip_ids)))}
    stops: dict[tuple[uuid.UUID, str], str] = {
        (s.trip_id, s.stop_type): s.address_text
        for s in await session.scalars(select(TripStop).where(TripStop.trip_id.in_(trip_ids)))
    }
    return {
        t.id: JobSummary(
            id=t.id,
            reference=t.reference,
            status=t.status,
            pickup_area=stops.get((t.id, "PICKUP"), ""),
            dropoff_area=stops.get((t.id, "DROPOFF"), ""),
            completed_at=t.completed_at,
            driver_earning_santim=t.driver_earning_santim,
        )
        for t in trips.values()
    }


@dataclass(frozen=True)
class TripEarning:
    trip_id: uuid.UUID
    reference: str
    completed_at: dt.datetime
    payment_method: str
    fare_santim: int  # F (final)
    commission_santim: int  # K
    promo_compensation_santim: int  # P on cash trips: the driver collected T = F + S - P
    adjustments_santim: int
    net_santim: int  # E = F - K
    cash_collected_santim: int  # T on cash trips


async def completed_earnings(
    session: AsyncSession, driver_id: uuid.UUID, start: dt.datetime, end: dt.datetime
) -> list[TripEarning]:
    """Completed trips of the driver in ``[start, end)``, newest first."""
    trips = await session.scalars(
        select(Trip)
        .where(
            Trip.driver_id == driver_id,
            Trip.status == "COMPLETED",
            Trip.completed_at >= start,
            Trip.completed_at < end,
        )
        .order_by(Trip.completed_at.desc())
    )
    out = []
    for t in trips:
        if t.completed_at is None or t.final_fare_santim is None:  # pragma: no cover
            continue
        cash = t.payment_method == "CASH"
        out.append(
            TripEarning(
                trip_id=t.id,
                reference=t.reference,
                completed_at=t.completed_at,
                payment_method=t.payment_method,
                fare_santim=t.final_fare_santim,
                commission_santim=t.commission_santim or 0,
                promo_compensation_santim=t.discount_santim if cash else 0,
                adjustments_santim=t.adjustment_santim,
                net_santim=t.driver_earning_santim or 0,
                cash_collected_santim=(
                    (t.final_total_santim or 0) + t.prior_balance_santim if cash else 0
                ),
            )
        )
    return out
