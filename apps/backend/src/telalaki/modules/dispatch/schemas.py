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
