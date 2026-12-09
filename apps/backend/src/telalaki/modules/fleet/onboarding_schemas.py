"""Driver vehicle bodies (API-066…070)."""

import datetime as dt
import re
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from telalaki.core.names import clean_person_name

VehicleDocType = Literal["LIBRE", "INSURANCE", "INSPECTION", "OWNER_AUTHORISATION", "OTHER"]
PhotoAngle = Literal[
    "FRONT", "BACK", "LEFT", "RIGHT", "CARGO_AREA", "CARRIER_BOX", "TRUNK", "INTERIOR_SEATS_FOLDED"
]

# Ethiopian plates: region (e.g. AA, OR, AM), code (1 to 5, e.g. 3 = commercial) and number.
# Loose shape checks only; the verification officer compares the plate with the libre.
PLATE_REGION = re.compile(r"^[A-Z]{2,4}$")
PLATE_CODE = re.compile(r"^[0-9]{1,2}$")
PLATE_NUMBER = re.compile(r"^[A-Z0-9]{3,8}$")


def _plate_part(value: str) -> str:
    return re.sub(r"[\s-]", "", value).upper()


class _Vehicle(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("plate_region", "plate_code", "plate_number", check_fields=False)
    @classmethod
    def _plate(cls, value: str | None) -> str | None:
        return None if value is None else _plate_part(value)

    @field_validator("owner_name", check_fields=False)
    @classmethod
    def _owner(cls, value: str | None) -> str | None:
        return None if value is None else clean_person_name(value)


class VehicleIn(_Vehicle):
    category_code: str = Field(max_length=40)
    make: str = Field(min_length=1, max_length=60)
    model: str = Field(min_length=1, max_length=60)
    year: int | None = Field(default=None, ge=1970, le=2100)
    colour: str = Field(min_length=1, max_length=30)
    plate_region: str = Field(max_length=10)
    plate_code: str = Field(max_length=5)
    plate_number: str = Field(max_length=12)
    owner_is_driver: bool = True
    owner_name: str | None = Field(default=None, max_length=200)
    capacity_kg: int = Field(gt=0, le=100_000)
    cargo_length_cm: int = Field(gt=0, le=2_000)
    cargo_width_cm: int = Field(gt=0, le=500)
    cargo_height_cm: int = Field(gt=0, le=500)
    has_weather_cover: bool = False


class VehiclePatch(_Vehicle):
    category_code: str | None = Field(default=None, max_length=40)
    make: str | None = Field(default=None, min_length=1, max_length=60)
    model: str | None = Field(default=None, min_length=1, max_length=60)
    year: int | None = Field(default=None, ge=1970, le=2100)
    colour: str | None = Field(default=None, min_length=1, max_length=30)
    plate_region: str | None = Field(default=None, max_length=10)
    plate_code: str | None = Field(default=None, max_length=5)
    plate_number: str | None = Field(default=None, max_length=12)
    owner_is_driver: bool | None = None
    owner_name: str | None = Field(default=None, max_length=200)
    capacity_kg: int | None = Field(default=None, gt=0, le=100_000)
    cargo_length_cm: int | None = Field(default=None, gt=0, le=2_000)
    cargo_width_cm: int | None = Field(default=None, gt=0, le=500)
    cargo_height_cm: int | None = Field(default=None, gt=0, le=500)
    has_weather_cover: bool | None = None


class VehicleDocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    doc_type: VehicleDocType
    file_id: uuid.UUID
    document_number: str | None = Field(default=None, min_length=1, max_length=40)
    expires_on: dt.date | None = None


class VehiclePhotoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_id: uuid.UUID


class DocumentOut(BaseModel):
    id: uuid.UUID
    doc_type: str
    status: str
    expires_on: dt.date | None
    rejection_code: str | None
    rejection_note: str | None
    created_at: dt.datetime


class PhotoOut(BaseModel):
    angle: str
    file_id: uuid.UUID


class VehicleOut(BaseModel):
    id: uuid.UUID
    category_code: str
    make: str
    model: str
    year: int | None
    colour: str
    plate_region: str
    plate_code: str
    plate_number: str
    owner_is_driver: bool
    owner_name: str
    capacity_kg: int
    cargo_length_cm: int
    cargo_width_cm: int
    cargo_height_cm: int
    has_weather_cover: bool
    status: str
    status_reason: str | None
    required_documents: list[str]
    required_photos: list[str]
    documents: list[DocumentOut]  # current (not superseded) documents
    photos: list[PhotoOut]


class VehiclesOut(BaseModel):
    items: list[VehicleOut]
