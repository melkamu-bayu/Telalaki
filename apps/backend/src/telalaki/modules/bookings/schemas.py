"""Booking request and response bodies (DOC-10 §10.3-10.4)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from telalaki.core.phone import InvalidPhoneError, normalize_et_mobile

PaymentMethod = Literal["CASH", "DIGITAL"]
CancelReason = Literal["CHANGED_MIND", "DRIVER_TOO_FAR", "FOUND_ANOTHER", "WRONG_DETAILS", "OTHER"]
MAX_BOOKING_PHOTOS = 5
MAX_DECLARED_VALUE_SANTIM = 20_000_000  # 200,000 ETB (Q-05)


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MoneyIn(_In):
    amount: int = Field(ge=0, le=MAX_DECLARED_VALUE_SANTIM)  # santim
    currency: Literal["ETB"] = "ETB"


class ReceiverIn(_In):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(max_length=20)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        try:
            return normalize_et_mobile(v)
        except InvalidPhoneError as exc:
            raise ValueError("Enter an Ethiopian mobile number") from exc


class CargoIn(_In):
    description: str | None = Field(default=None, max_length=500)
    photo_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_BOOKING_PHOTOS)
    declared_value: MoneyIn | None = None
    prohibited_goods_declared: Literal[True]  # FR-CUS-09: the customer must confirm

    @field_validator("photo_file_ids")
    @classmethod
    def _unique(cls, v: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(v)) != len(v):
            raise ValueError("Each photo only once")
        return v


class TripCreate(_In):
    quote_id: uuid.UUID
    payment_method: PaymentMethod
    receiver: ReceiverIn
    customer_order_reference: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9 _/#-]{1,64}$"
    )  # FR-CUS-33
    cargo: CargoIn


class CancelIn(_In):
    reason_code: CancelReason
    note: str | None = Field(default=None, max_length=300)


class MoneyOut(BaseModel):
    amount: int  # santim
    currency: str = "ETB"


class PlaceOut(BaseModel):
    lat: float
    lng: float
    address_text: str
    landmark_note: str | None = None


class RefOut(BaseModel):
    code: str
    name_en: str
    name_am: str


class TimelineOut(BaseModel):
    status: str
    at: dt.datetime


class ItemOut(BaseModel):
    line_no: int
    category: RefOut
    description: str
    quantity: int
    weight_per_piece_g: int
    size_preset: str | None
    dimensions_cm: list[int] | None
    handling: list[str]


class CargoOut(BaseModel):
    description: str | None
    total_weight_g: int
    total_pieces: int
    declared_value: MoneyOut | None
    items: list[ItemOut]
    photo_count: int


class DriverOut(BaseModel):
    id: uuid.UUID
    first_name: str
    rating: float | None
    phone: str


class VehicleOut(BaseModel):
    make: str
    model: str
    colour: str
    plate: str


class ReceiverOut(BaseModel):
    name: str
    phone: str


class PaymentOut(BaseModel):
    method: str
    status: str
    quoted_total: MoneyOut
    final_total: MoneyOut | None


class CancellationOut(BaseModel):
    allowed: bool
    fee: MoneyOut


class TripOut(BaseModel):
    id: uuid.UUID
    reference: str
    status: str
    status_timeline: list[TimelineOut]
    pickup: PlaceOut
    dropoff: PlaceOut
    service_type: RefOut
    vehicle_category: RefOut
    customer_order_reference: str | None
    cargo: CargoOut
    helpers_count: int
    floors: dict[str, int]
    driver: DriverOut | None
    vehicle: VehicleOut | None
    receiver: ReceiverOut
    # Shown to the customer once a driver is assigned, to pass on to the receiver (DOC-15 §7).
    delivery_code: str | None
    payment: PaymentOut
    cancellation: CancellationOut
    allowed_actions: list[str]
    created_at: dt.datetime


class TripSummaryOut(BaseModel):
    id: uuid.UUID
    reference: str
    status: str
    vehicle_category: RefOut
    pickup_address: str
    dropoff_address: str
    quoted_total: MoneyOut
    customer_order_reference: str | None
    created_at: dt.datetime


class TripsOut(BaseModel):
    items: list[TripSummaryOut]
    next_cursor: str | None


class CustomerContactOut(BaseModel):
    first_name: str
    phone: str


class DriverTripOut(BaseModel):
    """Driver view after acceptance (FR-DRV-09): exact places, contacts and the goods."""

    id: uuid.UUID
    reference: str
    status: str
    pickup: PlaceOut
    dropoff: PlaceOut
    customer: CustomerContactOut
    receiver: ReceiverOut
    service_type: RefOut
    vehicle_category: RefOut
    customer_order_reference: str | None
    cargo: CargoOut
    helpers_count: int
    floors: dict[str, int]
    payment_method: str
    quoted_total: MoneyOut
    driver_earning: MoneyOut
    status_timeline: list[TimelineOut]
