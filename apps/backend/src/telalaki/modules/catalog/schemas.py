"""Public catalog responses (API-014)."""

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
