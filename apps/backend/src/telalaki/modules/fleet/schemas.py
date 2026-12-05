"""Vehicle category responses (API-015)."""

import uuid

from pydantic import BaseModel


class VehicleCategoryOut(BaseModel):
    code: str
    vehicle_class: str
    cargo_space_type: str
    name_en: str
    name_am: str
    description_en: str | None
    description_am: str | None
    max_weight_kg: int
    max_volume_m3: float
    max_length_cm: int
    max_width_cm: int
    max_height_cm: int
    max_load_height_cm: int | None
    max_pieces: int | None  # None: no limit
    max_single_item_weight_kg: int | None  # None: up to the capacity
    is_weather_protected: bool
    max_helpers: int
    required_documents: list[str]
    required_photos: list[str]
    required_licence_classes: list[str]
    allowed_cargo_categories: list[str]  # fit matrix, rule F1


class VehicleCategoriesOut(BaseModel):
    city_id: uuid.UUID
    items: list[VehicleCategoryOut]
