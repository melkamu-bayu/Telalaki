"""Catalog settings bodies: vehicle categories (API-292) and the fit matrix (API-299)."""

import decimal
import uuid
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from telalaki.modules.fleet.onboarding_schemas import PhotoAngle

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
LicenceClass = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10)]
VehicleClass = Literal[
    "TWO_WHEELER", "PASSENGER_CAR", "SUV_WAGON", "THREE_WHEELER", "PICKUP", "TRUCK_SMALL",
    "TRUCK_MEDIUM", "TRUCK_LARGE",
]  # fmt: skip
CargoSpace = Literal[
    "CARRIER_BOX", "TRUNK_AND_SEAT", "ENCLOSED_CABIN", "OPEN_BED", "CLOSED_BOX", "OPEN_OR_CLOSED"
]
# The owner authorisation is added per vehicle when owner ≠ driver; OTHER is never required.
RequiredDocument = Literal["LIBRE", "INSURANCE", "INSPECTION"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VehicleCategoryPatch(_Body):
    vehicle_class: VehicleClass | None = None
    cargo_space_type: CargoSpace | None = None
    name_en: Name | None = None
    name_am: Name | None = None
    description_en: Description | None = None
    description_am: Description | None = None
    max_weight_kg: int | None = Field(default=None, gt=0, le=100_000)
    max_volume_m3: decimal.Decimal | None = Field(
        default=None, gt=0, le=1000, max_digits=6, decimal_places=2
    )
    max_length_cm: int | None = Field(default=None, gt=0, le=2_000)
    max_width_cm: int | None = Field(default=None, gt=0, le=500)
    max_height_cm: int | None = Field(default=None, gt=0, le=500)
    max_load_height_cm: int | None = Field(default=None, gt=0, le=600)
    max_pieces: int | None = Field(default=None, gt=0, le=10_000)
    max_single_item_weight_kg: int | None = Field(default=None, gt=0, le=100_000)
    is_weather_protected: bool | None = None
    max_helpers: int | None = Field(default=None, ge=0, le=10)
    required_documents: list[RequiredDocument] | None = Field(default=None, max_length=3)
    required_photos: list[PhotoAngle] | None = Field(default=None, min_length=1, max_length=8)
    required_licence_classes: list[LicenceClass] | None = Field(default=None, max_length=10)
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
    is_active: bool | None = None
    cities: dict[uuid.UUID, bool] | None = Field(default=None, max_length=50)
    reason: str | None = Field(default=None, min_length=3, max_length=500)


class VehicleCategoryIn(_Body):
    code: Code
    vehicle_class: VehicleClass
    cargo_space_type: CargoSpace
    name_en: Name
    name_am: Name
    description_en: Description | None = None
    description_am: Description | None = None
    max_weight_kg: int = Field(gt=0, le=100_000)
    max_volume_m3: decimal.Decimal = Field(gt=0, le=1000, max_digits=6, decimal_places=2)
    max_length_cm: int = Field(gt=0, le=2_000)
    max_width_cm: int = Field(gt=0, le=500)
    max_height_cm: int = Field(gt=0, le=500)
    max_load_height_cm: int | None = Field(default=None, gt=0, le=600)
    max_pieces: int | None = Field(default=None, gt=0, le=10_000)
    max_single_item_weight_kg: int | None = Field(default=None, gt=0, le=100_000)
    is_weather_protected: bool = False
    max_helpers: int = Field(default=0, ge=0, le=10)
    required_documents: list[RequiredDocument] = Field(max_length=3)
    required_photos: list[PhotoAngle] = Field(min_length=1, max_length=8)
    required_licence_classes: list[LicenceClass] = Field(default_factory=list, max_length=10)
    sort_order: int = Field(default=0, ge=0, le=10_000)
    is_active: bool = True
    cities: dict[uuid.UUID, bool] = Field(default_factory=dict, max_length=50)
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        for name in ("required_documents", "required_photos", "required_licence_classes"):
            values = getattr(self, name)
            if len(set(values)) != len(values):
                raise ValueError(f"{name} repeat")
        return self


class VehicleCategoryAdminOut(BaseModel):
    id: uuid.UUID
    code: str
    vehicle_class: str
    cargo_space_type: str
    name_en: str
    name_am: str
    description_en: str | None
    description_am: str | None
    max_weight_kg: int
    max_volume_m3: decimal.Decimal
    max_length_cm: int
    max_width_cm: int
    max_height_cm: int
    max_load_height_cm: int | None
    max_pieces: int | None
    max_single_item_weight_kg: int | None
    is_weather_protected: bool
    max_helpers: int
    required_documents: list[str]
    required_photos: list[str]
    required_licence_classes: list[str]
    sort_order: int
    is_active: bool
    cities: dict[uuid.UUID, bool]


class VehicleCategoriesAdminOut(BaseModel):
    items: list[VehicleCategoryAdminOut]


class FitMatrixOut(BaseModel):
    """Rule F1: which cargo categories each vehicle category may carry. The volume fill
    factor (rule F5, ``fit.volume_fill_factor``) is a versioned setting that comes with
    pricing (M4); it is reported here once it exists."""

    vehicle_categories: list[str]
    cargo_categories: list[str]  # bookable (not prohibited)
    allowed: dict[str, list[str]]  # vehicle category code -> cargo category codes


class FitMatrixIn(_Body):
    allowed: dict[Code, list[Code]]
    reason: str = Field(min_length=3, max_length=500)  # TC-ADM-048: changes carry a reason
