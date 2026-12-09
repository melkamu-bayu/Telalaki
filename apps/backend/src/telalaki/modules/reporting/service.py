"""Dashboard KPIs and operational alerts (API-210/211, FR-ADM-DSH-01/02, DOC-13 §4).

Figures come from the owning modules; nothing here reads another module's tables. Grants
scoped to cities see their cities only. Days and "today" are in Ethiopian time (UTC+3).

Not yet: unmet-demand areas (needs analytics events), payout failures (payouts come in a
later milestone), time-to-match trend charts beyond the daily series.
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.bookings.api import active_trips, customers_in, trip_kpis, trips_in
from telalaki.modules.catalog.api import setting_value, stuck_alert_minutes
from telalaki.modules.customers.api import customer_counts
from telalaki.modules.drivers.api import driver_counts, expiring_documents
from telalaki.modules.payments.api import failed_payments
from telalaki.modules.ratings.api import average_of_drivers
from telalaki.modules.reporting.schemas import (
    AlertOut,
    AlertsOut,
    CountsOut,
    DashboardOut,
    DayOut,
    MoneyOut,
    PeriodOut,
    TripFiguresOut,
)
from telalaki.modules.support.api import open_sos, open_ticket_counts
from telalaki.modules.tracking.api import last_fixes

EAT = dt.timezone(dt.timedelta(hours=3), "EAT")
PERIOD_DAYS = {"7d": 7, "30d": 30, "12m": 365}
MAX_CUSTOM_DAYS = 366
EXPIRING_WITHIN_DAYS = 7  # DOC-13 §4: documents expiring this week
FAILED_PAYMENTS_HOURS = 24
# A driver is on the way or has the goods: their position matters (DOC-15 X5).
GPS_STATUSES = (
    "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT", "ARRIVED_AT_DROPOFF",
    "DELIVERY_FAILED", "RETURNING",
)  # fmt: skip

Cities = frozenset[uuid.UUID] | None


def period_bounds(
    period: str, start: dt.date | None, end: dt.date | None, now: dt.datetime
) -> tuple[dt.datetime, dt.datetime]:
    """[from, to) in UTC for today / 7d / 30d / 12m (ending now) or custom whole days."""
    today = now.astimezone(EAT).date()
    midnight = dt.datetime.combine(today, dt.time(), EAT)
    if period == "today":
        return midnight, now
    if period in PERIOD_DAYS:
        return midnight - dt.timedelta(days=PERIOD_DAYS[period] - 1), now
    if start is None or end is None or end < start:
        raise AppError(
            422, "VALIDATION_ERROR", "Validation error",
            detail="A custom period needs from <= to (dates).",
        )  # fmt: skip
    if (end - start).days + 1 > MAX_CUSTOM_DAYS:
        raise AppError(422, "VALIDATION_ERROR", "Validation error", detail="At most 366 days.")
    return (
        dt.datetime.combine(start, dt.time(), EAT),
        dt.datetime.combine(end + dt.timedelta(days=1), dt.time(), EAT),
    )


async def dashboard(
    session: AsyncSession, cities: Cities, start: dt.datetime, end: dt.datetime, period: str
) -> DashboardOut:
    within = customers_in(cities) if cities is not None else None
    customers = await customer_counts(session, within)
    drivers = await driver_counts(session, cities)
    kpis = await trip_kpis(session, cities, start, end, EAT)
    trips = trips_in(cities)
    return DashboardOut(
        period=PeriodOut(name=period, start=start, end=end),
        customers=CountsOut(total=sum(customers.values()), by_status=customers),
        drivers=CountsOut(total=sum(drivers.by_status.values()), by_status=drivers.by_status),
        online_drivers=drivers.online,
        trips=TripFiguresOut(
            active_by_status=kpis.active_by_status,
            active=sum(kpis.active_by_status.values()),
            completed=kpis.completed,
            cancelled_by=kpis.cancelled_by,
            no_driver_found=kpis.no_driver_found,
            match_rate=kpis.match_rate,
            median_time_to_match_s=kpis.median_time_to_match_s,
            digital_share=kpis.digital_share,
        ),
        gmv=MoneyOut(amount=kpis.gmv_santim),
        commission=MoneyOut(amount=kpis.commission_santim),
        average_driver_rating=await average_of_drivers(session, trips, start, end),
        open_tickets_by_priority=await open_ticket_counts(
            session, trips if cities is not None else None
        ),
        days=[
            DayOut(
                date=d.day,
                completed=d.completed,
                cancelled=d.cancelled,
                no_driver_found=d.no_driver_found,
                gmv=MoneyOut(amount=d.gmv_santim),
            )
            for d in kpis.days
        ],
    )


@dataclass(frozen=True)
class _Thresholds:
    stuck: dict[uuid.UUID, dict[str, int]]
    gps_lost: dt.timedelta


async def _thresholds(session: AsyncSession) -> _Thresholds:
    minutes = await setting_value(session, "trip.gps_lost_alert_minutes")
    if isinstance(minutes, bool) or not isinstance(minutes, int):
        raise LookupError("setting trip.gps_lost_alert_minutes must be an integer")
    return _Thresholds(await stuck_alert_minutes(session), dt.timedelta(minutes=minutes))


async def alerts(session: AsyncSession, cities: Cities, now: dt.datetime) -> AlertsOut:
    """FR-ADM-DSH-02: stuck trips, SOS, GPS lost, failed payments, expiring documents;
    most urgent first."""
    limits = await _thresholds(session)
    items: list[AlertOut] = []
    for sos in await open_sos(session, trips_in(cities) if cities is not None else None):
        items.append(
            AlertOut(
                kind="SOS", severity="CRITICAL", at=sos.created_at, ticket_id=sos.id,
                trip_id=sos.trip_id, driver_id=sos.requester_id,
                message=f"SOS from a driver ({sos.reference})",
            )
        )  # fmt: skip
    active = await active_trips(session, cities)
    fixes = await last_fixes(session, [t.driver_id for t in active if t.driver_id])
    for trip in active:
        limit = limits.stuck.get(trip.service_type_id, {}).get(trip.status)
        stuck_for = now - trip.status_since
        if limit is not None and stuck_for > dt.timedelta(minutes=limit):
            items.append(
                AlertOut(
                    kind="STUCK_TRIP", severity="HIGH", at=trip.status_since, trip_id=trip.id,
                    driver_id=trip.driver_id,
                    message=f"{trip.reference} has been {trip.status} for "
                    f"{int(stuck_for.total_seconds() // 60)} min (limit {limit})",
                )
            )  # fmt: skip
        if trip.driver_id is not None and trip.status in GPS_STATUSES:
            fix = fixes.get(trip.driver_id)
            last = fix.recorded_at if fix else None
            if last is None or now - last > limits.gps_lost:
                items.append(
                    AlertOut(
                        kind="GPS_LOST", severity="HIGH", at=last or trip.status_since,
                        trip_id=trip.id, driver_id=trip.driver_id,
                        message=f"No driver location on {trip.reference} since "
                        + (last.astimezone(EAT).strftime("%H:%M") if last else "assignment"),
                    )
                )  # fmt: skip
    since = now - dt.timedelta(hours=FAILED_PAYMENTS_HOURS)
    for p in await failed_payments(
        session, since, trips_in(cities) if cities is not None else None
    ):
        items.append(
            AlertOut(
                kind="PAYMENT_FAILED", severity="MEDIUM", at=p.created_at, trip_id=p.trip_id,
                payment_id=p.id, message=f"Payment failed ({p.failure_code or 'no code'})",
            )
        )  # fmt: skip
    today = now.astimezone(EAT).date()
    for doc in await expiring_documents(session, cities, today, EXPIRING_WITHIN_DAYS):
        items.append(
            AlertOut(
                kind="DOCUMENT_EXPIRING", severity="LOW",
                at=dt.datetime.combine(doc.expires_on, dt.time(), EAT),
                driver_id=doc.driver_id,
                message=f"{doc.doc_type.replace('_', ' ').title()} expires on {doc.expires_on}",
            )
        )  # fmt: skip
    order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    items.sort(key=lambda a: (order[a.severity], a.at))
    counts: dict[str, int] = {}
    for a in items:
        counts[a.kind] = counts.get(a.kind, 0) + 1
    return AlertsOut(items=items, counts=counts, at=now)
