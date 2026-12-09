"""Quote request and response (API-037, DOC-10 §10.2)."""

import datetime as dt
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text300 = Annotated[str, Field(min_length=1, max_length=300)]
Cm = Annotated[int, Field(ge=1, le=2_000)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AddressIn(_In):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    address_text: Text300
    landmark_note: str | None = Field(default=None, max_length=300)
    google_place_id: str | None = Field(default=None, max_length=200)


class ItemIn(_In):
    cargo_category_id: uuid.UUID
    description: str = Field(min_length=2, max_length=120)  # trip_items (DOC-09)
    quantity: int = Field(ge=1, le=100)
    weight_per_piece_g: int = Field(ge=1, le=10_000_000)
    length_cm: Cm | None = None
    width_cm: Cm | None = None
    height_cm: Cm | None = None
    size_preset: str | None = Field(default=None, max_length=40)
    fragile: bool = False
    keep_upright: bool = False
    keep_dry: bool = False
    two_person_lift: bool = False

    @model_validator(mode="after")
    def _size(self) -> "ItemIn":
        dims = (self.length_cm, self.width_cm, self.height_cm)
        given = sum(d is not None for d in dims)
        if self.size_preset is not None and given:
            raise ValueError("send either dimensions or size_preset, not both")
        if self.size_preset is None and given != 3:
            raise ValueError("length_cm, width_cm and height_cm are required without size_preset")
        return self


class FloorsIn(_In):
    pickup: int = Field(default=0, ge=0, le=50)
    dropoff: int = Field(default=0, ge=0, le=50)


class QuoteIn(_In):
    pickup: AddressIn
    dropoff: AddressIn
    service_type: str = Field(min_length=1, max_length=40)
    vehicle_category_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    items: list[ItemIn] = Field(min_length=1, max_length=20)
    helpers_count: int = Field(default=0, ge=0, le=10)
    floors: FloorsIn = Field(default_factory=FloorsIn)
    promo_code: str | None = Field(default=None, max_length=40)


class MoneyOut(BaseModel):
    amount: int  # santim
    currency: str = "ETB"


class LineOut(BaseModel):
    code: str
    label: str  # English; the apps translate by ``code``
    amount: MoneyOut


class CategoryRefOut(BaseModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_am: str


class OptionOut(BaseModel):
    vehicle_category: CategoryRefOut
    suitable: bool
    recommended: bool = False
    quote_id: uuid.UUID | None = None
    breakdown: list[LineOut] | None = None
    total: MoneyOut | None = None
    expires_at: dt.datetime | None = None
    pickup_eta_s: int | None = None  # needs driver availability (dispatch), not computed yet
    unsuitable_reasons: list[str] | None = None


class RouteOut(BaseModel):
    distance_m: int
    duration_s: int
    polyline: str | None
    distance_source: Literal["ROUTES", "ESTIMATED"]


class QuotesOut(BaseModel):
    route: RouteOut
    options: list[OptionOut]
    pricing_status: Literal["PLACEHOLDER", "APPROVED"]
