"""Catalog responses (API-014, API-016, API-017, API-029)."""

import uuid

from pydantic import BaseModel


class LanguageOut(BaseModel):
    code: str
    name: str
    native_name: str


class CityOut(BaseModel):
    id: uuid.UUID
    name_en: str
    name_am: str


class LegalOut(BaseModel):
    # None until counsel-approved texts are published (drafts are hidden in production).
    terms_version: str | None
    privacy_version: str | None


class AppConfigOut(BaseModel):
    min_supported_version: dict[str, str]  # per app: customer, driver (semver)
    support_phone: str | None
    languages: list[LanguageOut]
    cities: list[CityOut]  # active cities (driver registration, DS-06)
    legal: LegalOut
    features: dict[str, bool]  # clients must ignore unknown flags


class CargoCategoryOut(BaseModel):
    id: uuid.UUID  # sent back as items[].cargo_category_id when quoting (API-037)
    code: str
    name_en: str
    name_am: str
    description_en: str | None
    description_am: str | None
    suggests_helpers: bool
    requires_dimensions: bool  # items need length, width and height (fit rule F4)
    requires_photo: bool  # the booking needs at least one photo (FR-CUS-06)
    is_prohibited: bool  # shown as "not allowed", never bookable


class CargoCategoriesOut(BaseModel):
    items: list[CargoCategoryOut]


class SizePresetOut(BaseModel):
    code: str
    length_cm: int
    width_cm: int
    height_cm: int
    max_weight_g: int


class ServiceTypeOut(BaseModel):
    code: str
    name_en: str
    name_am: str
    description_en: str | None
    description_am: str | None
    default_cargo_categories: list[str]
    size_presets: list[SizePresetOut]
    offers_helpers: bool
    has_loading_step: bool


class ServiceTypesOut(BaseModel):
    city_id: uuid.UUID
    items: list[ServiceTypeOut]


class ServiceAreaCheckOut(BaseModel):
    inside: bool
    city_id: uuid.UUID | None
    service_area_id: uuid.UUID | None
