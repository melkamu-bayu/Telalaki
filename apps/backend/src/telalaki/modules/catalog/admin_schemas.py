"""Catalog settings bodies: cargo categories (API-293) and service types (API-298)."""

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from telalaki.modules.catalog.service import SIZE_PRESETS

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")]
NameEn = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
NameAm = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
# Trip statuses that can get stuck (DOC-15 §3) -> minutes before an ops alert.
STUCK_STATUSES = frozenset(
    {"DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT", "ARRIVED_AT_DROPOFF"}
)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CargoCategoryPatch(_Body):
    name_en: NameEn | None = None
    name_am: NameAm | None = None
    description_en: Description | None = None
    description_am: Description | None = None
    surcharge_bps: int | None = Field(default=None, ge=0, le=10_000)
    suggests_helpers: bool | None = None
    requires_dimensions: bool | None = None
    requires_photo: bool | None = None
    is_prohibited: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
    is_active: bool | None = None
    reason: str | None = Field(default=None, min_length=3, max_length=500)  # for the audit


class CargoCategoryIn(_Body):
    code: Code
    name_en: NameEn
    name_am: NameAm
    description_en: Description | None = None
    description_am: Description | None = None
    surcharge_bps: int = Field(default=0, ge=0, le=10_000)
    suggests_helpers: bool = False
    requires_dimensions: bool = False
    requires_photo: bool = False
    is_prohibited: bool = False
    sort_order: int = Field(default=0, ge=0, le=10_000)
    is_active: bool = True
    reason: str | None = Field(default=None, min_length=3, max_length=500)


class CargoCategoryAdminOut(BaseModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_am: str
    description_en: str | None
    description_am: str | None
    surcharge_bps: int
    suggests_helpers: bool
    requires_dimensions: bool
    requires_photo: bool
    is_prohibited: bool
    sort_order: int
    is_active: bool


class CargoCategoriesAdminOut(BaseModel):
    items: list[CargoCategoryAdminOut]


def _presets(value: list[str] | None) -> list[str] | None:
    if value is not None:
        unknown = sorted(set(value) - set(SIZE_PRESETS))
        if unknown:
            raise ValueError(f"unknown size presets: {', '.join(unknown)}")
        if len(set(value)) != len(value):
            raise ValueError("size presets repeat")
    return value


def _stuck(value: dict[str, int] | None) -> dict[str, int] | None:
    if value is not None:
        unknown = sorted(set(value) - STUCK_STATUSES)
        if unknown:
            raise ValueError(f"unknown trip statuses: {', '.join(unknown)}")
        if any(not 1 <= minutes <= 1440 for minutes in value.values()):
            raise ValueError("minutes must be between 1 and 1440")
    return value


class ServiceTypePatch(_Body):
    name_en: NameEn | None = None
    name_am: NameAm | None = None
    description_en: Description | None = None
    description_am: Description | None = None
    default_cargo_category_codes: list[Code] | None = Field(default=None, max_length=20)
    size_presets: list[str] | None = Field(default=None, max_length=10)
    offers_helpers: bool | None = None
    has_loading_step: bool | None = None
    stuck_alert_minutes: dict[str, int] | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
    is_active: bool | None = None
    # Per-city activation (FR-ADM-CFG-07): city id -> active.
    cities: dict[uuid.UUID, bool] | None = Field(default=None, max_length=50)
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    _p = field_validator("size_presets")(_presets)
    _s = field_validator("stuck_alert_minutes")(_stuck)


class ServiceTypeIn(_Body):
    code: Code
    name_en: NameEn
    name_am: NameAm
    description_en: Description | None = None
    description_am: Description | None = None
    default_cargo_category_codes: list[Code] = Field(default_factory=list, max_length=20)
    size_presets: list[str] = Field(default_factory=list, max_length=10)
    offers_helpers: bool = False
    has_loading_step: bool = True
    stuck_alert_minutes: dict[str, int] = Field(default_factory=dict)
    sort_order: int = Field(default=0, ge=0, le=10_000)
    is_active: bool = True
    cities: dict[uuid.UUID, bool] = Field(default_factory=dict, max_length=50)
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    _p = field_validator("size_presets")(_presets)
    _s = field_validator("stuck_alert_minutes")(_stuck)


class ServiceTypeAdminOut(BaseModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_am: str
    description_en: str | None
    description_am: str | None
    default_cargo_category_codes: list[str]
    size_presets: list[str]
    offers_helpers: bool
    has_loading_step: bool
    stuck_alert_minutes: dict[str, int]
    sort_order: int
    is_active: bool
    cities: dict[uuid.UUID, bool]


class ServiceTypesAdminOut(BaseModel):
    items: list[ServiceTypeAdminOut]
