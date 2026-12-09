"""What drivers see about their own work: job history (API-078), earnings (API-083,
FR-DRV-17) and performance (API-092, FR-DRV-20, DOC-15 §19).

Performance uses the last 30 days of offers and assignments and the ratings windows of
FR-SYS-11; customers stay anonymous (only averages are shown).
"""

import base64
import datetime as dt
import json
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.bookings.api import completed_earnings, job_summaries
from telalaki.modules.catalog.api import city_timezone
from telalaki.modules.dispatch.models import DriverAssignment, TripOffer
from telalaki.modules.dispatch.schemas import (
    EarningsOut,
    JobOut,
    JobsOut,
    PerformanceOut,
    TripEarningOut,
)
from telalaki.modules.drivers.api import driver_city
from telalaki.modules.ratings.api import PERFORMANCE_WINDOW, average

KPI_DAYS = 30
RATING_WARNING, RATING_REVIEW = 4.2, 3.8  # DOC-15 §19 [BASELINE]
CANCEL_WARNING, CANCEL_FLAG = 0.15, 0.25
OUTCOMES = {
    "completed": ("COMPLETED",),
    "cancelled": ("DRIVER_CANCELLED", "REASSIGNED", "TRIP_CANCELLED"),
}


def _validation(field: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": "invalid", "message": message}],
    )


def _cursor(at: dt.datetime, row_id: uuid.UUID) -> str:
    raw = json.dumps([at.isoformat(), str(row_id)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(cursor: str) -> tuple[dt.datetime, uuid.UUID]:
    try:
        at, row_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return dt.datetime.fromisoformat(at), uuid.UUID(row_id)
    except (ValueError, TypeError) as exc:
        raise _validation("cursor", "Start from the first page.") from exc


async def jobs(
    session: AsyncSession, driver_id: uuid.UUID, outcome: str | None, cursor: str | None, limit: int
) -> JobsOut:
    query = (
        select(DriverAssignment)
        .where(DriverAssignment.driver_id == driver_id)
        .order_by(DriverAssignment.assigned_at.desc(), DriverAssignment.id.desc())
        .limit(limit + 1)
    )
    if outcome is not None:
        query = query.where(DriverAssignment.end_reason.in_(OUTCOMES[outcome]))
    if cursor:
        at, row_id = _decode(cursor)
        query = query.where(
            func.row(DriverAssignment.assigned_at, DriverAssignment.id) < func.row(at, row_id)
        )
    rows = list(await session.scalars(query))
    page = rows[:limit]
    trips = await job_summaries(session, [a.trip_id for a in page])
    items = []
    for a in page:
        t = trips[a.trip_id]
        completed = a.end_reason == "COMPLETED"
        items.append(
            JobOut(
                trip_id=t.id,
                reference=t.reference,
                outcome=a.end_reason or "IN_PROGRESS",
                trip_status=t.status if a.end_reason in (None, "COMPLETED") else None,
                pickup_area=t.pickup_area,
                dropoff_area=t.dropoff_area,
                assigned_at=a.assigned_at,
                ended_at=a.ended_at,
                earning=(
                    {"amount": t.driver_earning_santim}
                    if completed and t.driver_earning_santim is not None
                    else None
                ),
            )
        )
    more = len(rows) > limit and page
    return JobsOut(
        items=items, next_cursor=_cursor(page[-1].assigned_at, page[-1].id) if more else None
    )


async def _timezone(session: AsyncSession, driver_id: uuid.UUID) -> ZoneInfo:
    city = await driver_city(session, driver_id)
    return ZoneInfo(await city_timezone(session, city) if city else "Africa/Addis_Ababa")


async def earnings(
    session: AsyncSession,
    driver_id: uuid.UUID,
    period: str,
    start_day: dt.date | None,
    end_day: dt.date | None,
    now: dt.datetime,
) -> EarningsOut:
    """Totals and per-trip breakdown for today, this week (from Monday) or given days."""
    tz = await _timezone(session, driver_id)
    today = now.astimezone(tz).date()
    if period == "today":
        first, last = today, today
    elif period == "week":
        first, last = today - dt.timedelta(days=today.weekday()), today
    else:
        if start_day is None or end_day is None:
            raise _validation("from", "Give both from and to for a custom period.")
        if end_day < start_day or (end_day - start_day).days > 92:
            raise _validation("to", "Choose up to 93 days, ending after the start.")
        first, last = start_day, end_day
    start = dt.datetime.combine(first, dt.time(), tz)
    end = dt.datetime.combine(last + dt.timedelta(days=1), dt.time(), tz)
    trips = await completed_earnings(session, driver_id, start, end)

    def money(amount: int) -> dict[str, int]:
        return {"amount": amount}

    return EarningsOut(
        period=period,
        from_date=first,
        to_date=last,
        trips=len(trips),
        gross_fares=money(sum(t.fare_santim for t in trips)),
        commission=money(sum(t.commission_santim for t in trips)),
        promo_compensation=money(sum(t.promo_compensation_santim for t in trips)),
        adjustments=money(sum(t.adjustments_santim for t in trips)),
        net=money(sum(t.net_santim for t in trips)),
        cash_collected=money(sum(t.cash_collected_santim for t in trips)),
        items=[
            TripEarningOut(
                trip_id=t.trip_id,
                reference=t.reference,
                completed_at=t.completed_at,
                payment_method=t.payment_method,
                fare=money(t.fare_santim),
                commission=money(t.commission_santim),
                promo_compensation=money(t.promo_compensation_santim),
                adjustments=money(t.adjustments_santim),
                net=money(t.net_santim),
            )
            for t in trips
        ],
    )


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


async def performance(
    session: AsyncSession, driver_id: uuid.UUID, now: dt.datetime
) -> PerformanceOut:
    since = now - dt.timedelta(days=KPI_DAYS)
    offers = dict(
        (
            await session.execute(
                select(TripOffer.status, func.count())
                .where(TripOffer.driver_id == driver_id, TripOffer.sent_at >= since)
                .group_by(TripOffer.status)
            )
        ).all()
    )
    answered = sum(offers.get(s, 0) for s in ("ACCEPTED", "DECLINED", "EXPIRED"))
    ends = dict(
        (
            await session.execute(
                select(DriverAssignment.end_reason, func.count())
                .where(
                    DriverAssignment.driver_id == driver_id, DriverAssignment.assigned_at >= since
                )
                .group_by(DriverAssignment.end_reason)
            )
        ).all()
    )
    assigned = sum(ends.values())
    finished = ends.get("COMPLETED", 0)
    cancelled = ends.get("DRIVER_CANCELLED", 0)
    overall, count = await average(session, driver_id, 100)
    recent, recent_count = await average(session, driver_id, PERFORMANCE_WINDOW)
    cancel_rate = _rate(cancelled, assigned)
    flags = []
    if recent is not None and recent_count >= PERFORMANCE_WINDOW:
        if recent < RATING_REVIEW:
            flags.append("RATING_REVIEW")
        elif recent < RATING_WARNING:
            flags.append("RATING_WARNING")
    if cancel_rate is not None:
        if cancel_rate > CANCEL_FLAG:
            flags.append("CANCELLATION_FLAG")
        elif cancel_rate > CANCEL_WARNING:
            flags.append("CANCELLATION_WARNING")
    return PerformanceOut(
        rating=float(overall) if overall is not None else None,
        rating_count=count,
        rating_last_50=float(recent) if recent is not None else None,
        period_days=KPI_DAYS,
        offers=answered,
        acceptance_rate=_rate(offers.get("ACCEPTED", 0), answered),
        trips_assigned=assigned,
        trips_completed=finished,
        completion_rate=_rate(finished, assigned),
        driver_cancellations=cancelled,
        cancellation_rate=cancel_rate,
        flags=flags,
    )
