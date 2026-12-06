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


class AcceptedFeeIn(_In):
    amount: int = Field(ge=0, le=100_000_000)  # santim
    currency: Literal["ETB"] = "ETB"


class CancelIn(_In):
    reason_code: CancelReason
    note: str | None = Field(default=None, max_length=300)
    # The fee from the preview (API-042) the customer agreed to; required when a fee applies.
    accepted_fee: AcceptedFeeIn | None = None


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
    # An earlier unpaid cancellation fee collected with this cash trip (DOC-16 §7).
    previous_balance: MoneyOut | None = None
    cancellation_fee: MoneyOut | None = None


class CancellationOut(BaseModel):
    allowed: bool
    fee: MoneyOut


class CancellationPreviewOut(BaseModel):
    """API-042: what cancelling now would cost (DOC-16 §7)."""

    allowed: bool
    scenario: Literal[
        "FREE", "WITHIN_GRACE", "CUSTOMER_AFTER_GRACE", "CUSTOMER_AFTER_ARRIVAL", "NOT_ALLOWED"
    ]
    fee: MoneyOut
    fee_waived_driver_late: bool
    free_until: dt.datetime | None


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
    # Proof of delivery (FR-CUS-20) and signed photo links (only on GET /v1/trips/{id}).
    proof_of_delivery: "ProofOut | None" = None
    my_rating: "RatingOut | None" = None
    photos: "list[PhotoOut]" = Field(default_factory=list)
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
    allowed_events: list[str]
    cash_to_collect: MoneyOut | None = None  # delivered cash trip awaiting confirmation
    can_rate: bool = False  # the driver may still rate the customer (FR-DRV-20)
    my_rating: "RatingOut | None" = None


EventType = Literal[
    "ARRIVED_AT_PICKUP", "START_LOADING", "PICKED_UP", "ARRIVED_AT_DROPOFF", "DELIVERED",
    "CANNOT_DELIVER", "DRIVER_CANCEL", "CUSTOMER_NO_SHOW",
]  # fmt: skip
CannotDeliverReason = Literal[
    "RECEIVER_ABSENT", "RECEIVER_REFUSED", "ADDRESS_UNREACHABLE", "CARGO_DAMAGED",
    "VEHICLE_BREAKDOWN", "OTHER",
]  # fmt: skip
DriverCancelReason = Literal[
    "VEHICLE_BREAKDOWN", "CARGO_MISMATCH", "PROHIBITED_GOODS", "VEHICLE_UNSUITABLE",
    "EMERGENCY", "OTHER",
]  # fmt: skip


class EventLocationIn(_In):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=10_000)


class EventPayloadIn(_In):
    photo_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)
    note: str | None = Field(default=None, max_length=500)
    delivery_code: str | None = Field(default=None, max_length=8)
    receiver_name: str | None = Field(default=None, min_length=2, max_length=100)
    signature_file_id: uuid.UUID | None = None
    reason_code: str | None = Field(default=None, max_length=40)
    cargo_mismatch: bool = False  # PICKED_UP: goods differ from the list (DOC-15 §8)
    # Arrival outside the geofence when the GPS fix is poor (DOC-15 §3, flagged).
    geofence_override_reason: str | None = Field(default=None, min_length=10, max_length=300)
    # CUSTOMER_NO_SHOW: when the driver called the customer, as logged by the app (FR-DRV-13).
    call_attempts: list[dt.datetime] = Field(default_factory=list, max_length=20)


class TripEventIn(_In):
    """API-080 (DOC-10 §10.5). ``event_id`` is made on the device: a replayed event is applied
    once (offline queue, FR-DRV-16)."""

    event_id: uuid.UUID
    type: EventType
    client_time: dt.datetime | None = None
    location: EventLocationIn
    payload: EventPayloadIn = Field(default_factory=EventPayloadIn)


class PhotoOut(BaseModel):
    stage: str
    url: str
    expires_at: dt.datetime


class RatingIn(_In):
    """FR-CUS-23 / FR-DRV-20: 1-5 stars, optional tags and comment (<= 500)."""

    stars: int = Field(ge=1, le=5)
    tags: list[str] = Field(default_factory=list, max_length=7)
    comment: str | None = Field(default=None, min_length=1, max_length=500)


class RatingOut(BaseModel):
    stars: int
    tags: list[str]
    comment: str | None


class ProofOut(BaseModel):
    delivered_at: dt.datetime
    method: str
    receiver_name: str | None
    has_signature: bool
    distance_to_dropoff_m: int | None


TripOut.model_rebuild()
DriverTripOut.model_rebuild()
