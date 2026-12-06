"""Dashboard, alerts and customer administration (API-210/211, API-220…223)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from telalaki.modules.bookings.api import AdminTripsOut
from telalaki.modules.customers.api import CustomerRow
from telalaki.modules.payments.api import PaymentRow
from telalaki.modules.ratings.api import RatingRow
from telalaki.modules.support.api import TicketRow


class MoneyOut(BaseModel):
    amount: int  # santim
    currency: str = "ETB"


class PeriodOut(BaseModel):
    name: str
    start: dt.datetime
    end: dt.datetime


class CountsOut(BaseModel):
    total: int
    by_status: dict[str, int]


class TripFiguresOut(BaseModel):
    active: int
    active_by_status: dict[str, int]
    completed: int
    cancelled_by: dict[str, int]  # CUSTOMER / DRIVER / ADMIN / SYSTEM
    no_driver_found: int
    match_rate: float | None
    median_time_to_match_s: int | None
    digital_share: float | None


class DayOut(BaseModel):
    date: dt.date
    completed: int
    cancelled: int
    no_driver_found: int
    gmv: MoneyOut


class DashboardOut(BaseModel):
    period: PeriodOut
    customers: CountsOut
    drivers: CountsOut
    online_drivers: int
    trips: TripFiguresOut
    gmv: MoneyOut  # completed trips' totals
    commission: MoneyOut  # Telalaki's commission on completed trips (net revenue)
    average_driver_rating: float | None
    open_tickets_by_priority: dict[str, int]
    days: list[DayOut]


class AlertOut(BaseModel):
    kind: Literal["SOS", "STUCK_TRIP", "GPS_LOST", "PAYMENT_FAILED", "DOCUMENT_EXPIRING"]
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    at: dt.datetime
    message: str
    trip_id: uuid.UUID | None = None
    driver_id: uuid.UUID | None = None
    ticket_id: uuid.UUID | None = None
    payment_id: uuid.UUID | None = None


class AlertsOut(BaseModel):
    items: list[AlertOut]
    counts: dict[str, int]
    at: dt.datetime


class CustomersOut(BaseModel):
    items: list[CustomerRow]
    total: int


class CustomerDetailOut(BaseModel):
    customer: CustomerRow
    balance_owed: MoneyOut  # unpaid cancellation fees (DOC-16 §7)
    trips: AdminTripsOut  # the latest 20 (in the admin's cities)
    payments: list[PaymentRow]
    ratings_given: list[RatingRow]
    ratings_received: list[RatingRow]
    tickets: list[TicketRow]


class CustomerStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=5, max_length=500)
