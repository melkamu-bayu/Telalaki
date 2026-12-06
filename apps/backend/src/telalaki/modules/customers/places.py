"""Saved places (API-033…036, FR-CUS-02): at most 20 per customer."""

import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.phone import InvalidPhoneError, normalize_et_mobile
from telalaki.modules.customers.models import Customer
from telalaki.modules.customers.places_models import SavedPlace

MAX_PLACES = 20
PlaceType = Literal["HOME", "WORK", "SHOP", "WAREHOUSE", "OTHER"]
Lat = Annotated[float, Field(ge=-90, le=90)]
Lng = Annotated[float, Field(ge=-180, le=180)]


def _phone(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    try:
        return normalize_et_mobile(value)
    except InvalidPhoneError as exc:
        raise ValueError("enter an Ethiopian mobile number") from exc


class _PlaceFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("contact_phone", check_fields=False)
    @classmethod
    def _contact_phone(cls, value: str | None) -> str | None:
        return _phone(value)


class SavedPlaceIn(_PlaceFields):
    label: str = Field(min_length=1, max_length=40)
    place_type: PlaceType = "OTHER"
    lat: Lat
    lng: Lng
    address_text: str = Field(min_length=1, max_length=300)
    landmark_note: str | None = Field(default=None, max_length=200)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = Field(default=None, max_length=20)
    google_place_id: str | None = Field(default=None, max_length=200)


class SavedPlacePatch(_PlaceFields):
    label: str | None = Field(default=None, min_length=1, max_length=40)
    place_type: PlaceType | None = None
    lat: Lat | None = None
    lng: Lng | None = None
    address_text: str | None = Field(default=None, min_length=1, max_length=300)
    landmark_note: str | None = Field(default=None, max_length=200)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = Field(default=None, max_length=20)
    google_place_id: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _together(self) -> "SavedPlacePatch":
        sent = self.model_fields_set
        if ("lat" in sent) != ("lng" in sent):
            raise ValueError("send lat and lng together")
        for key in ("label", "place_type", "lat", "lng", "address_text"):
            if key in sent and getattr(self, key) is None:
                raise ValueError(f"{key} cannot be empty")
        return self


class SavedPlaceOut(BaseModel):
    id: uuid.UUID
    label: str
    place_type: str
    lat: float
    lng: float
    address_text: str
    landmark_note: str | None
    contact_name: str | None
    contact_phone: str | None
    google_place_id: str | None


class SavedPlacesOut(BaseModel):
    items: list[SavedPlaceOut]
    max: int = MAX_PLACES


def _point(lat: float, lng: float) -> Any:
    return func.ST_GeogFromText(f"SRID=4326;POINT({lng!r} {lat!r})")


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


_COLUMNS = (
    SavedPlace,
    func.ST_Y(func.geometry(SavedPlace.location)),
    func.ST_X(func.geometry(SavedPlace.location)),
)


def _out(p: SavedPlace, lat: float, lng: float) -> SavedPlaceOut:
    return SavedPlaceOut(
        id=p.id, label=p.label, place_type=p.place_type, lat=lat, lng=lng,
        address_text=p.address_text, landmark_note=p.landmark_note,
        contact_name=p.contact_name, contact_phone=p.contact_phone,
        google_place_id=p.google_place_id,
    )  # fmt: skip


async def _one(session: AsyncSession, customer_id: uuid.UUID, place_id: uuid.UUID) -> SavedPlaceOut:
    row = (
        await session.execute(
            select(*_COLUMNS).where(
                SavedPlace.id == place_id, SavedPlace.customer_id == customer_id
            )
        )
    ).first()
    if row is None:
        raise _not_found()
    return _out(row[0], row[1], row[2])


async def _customer(session: AsyncSession, customer_id: uuid.UUID) -> Customer:
    """Locked, so two concurrent creates cannot both pass the limit."""
    customer = await session.get(Customer, customer_id, with_for_update=True)
    if customer is None:
        raise AppError(404, "PROFILE_NOT_FOUND", "Profile not found")
    return customer


async def list_places(session: AsyncSession, customer_id: uuid.UUID) -> SavedPlacesOut:
    rows = await session.execute(
        select(*_COLUMNS)
        .where(SavedPlace.customer_id == customer_id)
        .order_by(SavedPlace.created_at, SavedPlace.id)
    )
    return SavedPlacesOut(items=[_out(p, lat, lng) for p, lat, lng in rows.all()])


async def create_place(
    session: AsyncSession, customer_id: uuid.UUID, body: SavedPlaceIn
) -> SavedPlaceOut:
    await _customer(session, customer_id)
    count = await session.scalar(select(func.count()).where(SavedPlace.customer_id == customer_id))
    if (count or 0) >= MAX_PLACES:
        raise AppError(
            409, "SAVED_PLACES_LIMIT", "Too many saved places",
            detail=f"You can save up to {MAX_PLACES} places. Delete one first.",
        )  # fmt: skip
    place = SavedPlace(
        id=uuid.uuid4(), customer_id=customer_id, label=body.label, place_type=body.place_type,
        location=_point(body.lat, body.lng), address_text=body.address_text,
        landmark_note=body.landmark_note or None, contact_name=body.contact_name or None,
        contact_phone=body.contact_phone, google_place_id=body.google_place_id,
    )  # fmt: skip
    session.add(place)
    await session.flush()
    out = await _one(session, customer_id, place.id)
    await session.commit()
    return out


async def update_place(
    session: AsyncSession, customer_id: uuid.UUID, place_id: uuid.UUID, body: SavedPlacePatch
) -> SavedPlaceOut:
    place = await session.scalar(
        select(SavedPlace)
        .where(SavedPlace.id == place_id, SavedPlace.customer_id == customer_id)
        .with_for_update()
    )
    if place is None:
        raise _not_found()
    changes = body.model_dump(exclude_unset=True)
    if "lat" in changes:
        place.location = _point(changes.pop("lat"), changes.pop("lng"))
    for key, value in changes.items():
        setattr(place, key, value if value != "" else None)
    await session.flush()
    out = await _one(session, customer_id, place.id)
    await session.commit()
    return out


async def delete_place(session: AsyncSession, customer_id: uuid.UUID, place_id: uuid.UUID) -> None:
    place = await session.scalar(
        select(SavedPlace).where(SavedPlace.id == place_id, SavedPlace.customer_id == customer_id)
    )
    if place is None:
        raise _not_found()
    await session.delete(place)
    await session.commit()
