"""Admin views of trips (API-250/251, DOC-13 §8)."""

import datetime as dt
import uuid

from pydantic import BaseModel

from telalaki.modules.bookings.schemas import MoneyOut, TripOut


class PersonOut(BaseModel):
    id: uuid.UUID
    full_name: str | None
    phone: str


class AdminTripRowOut(BaseModel):
    id: uuid.UUID
    reference: str
    status: str
    city_id: uuid.UUID
    service_type: str
    vehicle_category: str
    customer: PersonOut
    driver: PersonOut | None
    payment_method: str
    payment_status: str
    total: MoneyOut  # final total once known, else the quoted total
    customer_order_reference: str | None
    requested_at: dt.datetime
    updated_at: dt.datetime


class AdminTripsOut(BaseModel):
    items: list[AdminTripRowOut]
    total: int


class AdminTimelineOut(BaseModel):
    from_status: str | None
    to_status: str
    actor_type: str
    actor_id: uuid.UUID | None
    reason_code: str | None
    note: str | None
    lat: float | None
    lng: float | None
    client_time: dt.datetime | None  # set when the step was recorded offline
    at: dt.datetime


class AdminProofOut(BaseModel):
    proof_type: str
    method: str
    receiver_name: str | None
    has_signature: bool
    distance_to_stop_m: int | None
    override_by: uuid.UUID | None
    override_reason: str | None
    at: dt.datetime


class AdminPhotoOut(BaseModel):
    stage: str
    url: str
    expires_at: dt.datetime
    uploaded_by: uuid.UUID
    at: dt.datetime


class AdminMoneyOut(BaseModel):
    quoted_total: MoneyOut
    waiting_fee: MoneyOut
    adjustment: MoneyOut
    discount: MoneyOut
    cancellation_fee: MoneyOut
    prior_balance: MoneyOut
    final_fare: MoneyOut | None
    final_total: MoneyOut | None
    commission: MoneyOut | None
    driver_earning: MoneyOut | None


class PostingLineOut(BaseModel):
    account_type: str
    owner_user_id: uuid.UUID | None
    amount: int  # santim; positive = debit


class PostingOut(BaseModel):
    transaction_id: uuid.UUID
    tx_type: str
    description: str
    at: dt.datetime
    lines: list[PostingLineOut]


class AdminTripOut(BaseModel):
    """The customer's view of the trip (without the delivery code), plus what operations
    needs: parties, full timeline, proofs, photos, money and ledger postings."""

    trip: TripOut
    city_id: uuid.UUID
    customer: PersonOut
    driver: PersonOut | None
    vehicle_id: uuid.UUID | None
    cancelled_by: str | None
    cancel_reason_code: str | None
    cancel_reason_note: str | None
    fit_override_by: uuid.UUID | None
    fit_override_reason: str | None
    timeline: list[AdminTimelineOut]
    proofs: list[AdminProofOut]
    photos: list[AdminPhotoOut]
    money: AdminMoneyOut
    postings: list[PostingOut]
