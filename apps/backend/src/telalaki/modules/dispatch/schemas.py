"""Driver availability and offer bodies (API-072, API-074…076)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict

DeclineReason = Literal["TOO_FAR", "GOODS_UNSUITABLE", "BUSY", "LOW_FARE", "OTHER"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AvailabilityIn(_In):
    online: bool


class AvailabilityOut(BaseModel):
    online: bool


class DeclineIn(_In):
    reason: DeclineReason | None = None


class MoneyOut(BaseModel):
    amount: int  # santim
    currency: str = "ETB"


class ItemSummaryOut(BaseModel):
    pieces: int
    total_weight_g: int
    largest_item_cm: list[int]
    heaviest_piece_g: int
    handling: list[str]


class OfferOut(BaseModel):
    """FR-DRV-07: enough to decide, no exact address or contact before accepting."""

    id: uuid.UUID
    trip_id: uuid.UUID
    expires_at: dt.datetime
    pickup_area: str
    dropoff_area: str
    pickup_distance_m: int
    pickup_eta_s: int | None
    trip_distance_m: int
    service_type: str
    items: ItemSummaryOut
    helpers_count: int
    customer_order_reference: str | None
    payment_method: str
    fare: MoneyOut
    driver_earning: MoneyOut
    is_category_upgrade: bool


class JobOut(BaseModel):
    trip_id: uuid.UUID
    reference: str
    outcome: str  # IN_PROGRESS | COMPLETED | DRIVER_CANCELLED | REASSIGNED | TRIP_CANCELLED
    trip_status: str | None  # shown while the trip is still the driver's
    pickup_area: str
    dropoff_area: str
    assigned_at: dt.datetime
    ended_at: dt.datetime | None
    earning: MoneyOut | None


class JobsOut(BaseModel):
    items: list[JobOut]
    next_cursor: str | None


class TripEarningOut(BaseModel):
    trip_id: uuid.UUID
    reference: str
    completed_at: dt.datetime
    payment_method: str
    fare: MoneyOut
    commission: MoneyOut
    promo_compensation: MoneyOut
    adjustments: MoneyOut
    net: MoneyOut


class EarningsOut(BaseModel):
    period: Literal["today", "week", "custom"]
    from_date: dt.date
    to_date: dt.date
    trips: int
    gross_fares: MoneyOut
    commission: MoneyOut
    promo_compensation: MoneyOut
    adjustments: MoneyOut
    net: MoneyOut
    cash_collected: MoneyOut
    items: list[TripEarningOut]


class PerformanceOut(BaseModel):
    rating: float | None
    rating_count: int
    rating_last_50: float | None
    period_days: int
    offers: int
    acceptance_rate: float | None
    trips_assigned: int
    trips_completed: int
    completion_rate: float | None
    driver_cancellations: int
    cancellation_rate: float | None
    flags: list[str]
