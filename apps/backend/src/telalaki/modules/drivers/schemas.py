import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from telalaki.core.names import clean_person_name
from telalaki.core.phone import InvalidPhoneError, normalize_et_mobile

VERSION = r"^[A-Za-z0-9._-]{1,32}$"


class DriverProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(max_length=200)
    date_of_birth: dt.date
    gender: Literal["FEMALE", "MALE", "UNDISCLOSED"] | None = None
    city_id: uuid.UUID
    emergency_contact_name: str = Field(max_length=200)
    emergency_contact_phone: str = Field(max_length=20)
    accepted_terms_version: str = Field(pattern=VERSION)
    accepted_privacy_version: str = Field(pattern=VERSION)

    @field_validator("full_name", "emergency_contact_name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_person_name(value)

    @field_validator("emergency_contact_phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        try:
            return normalize_et_mobile(value)
        except InvalidPhoneError as exc:
            raise ValueError("Ethiopian mobile number required") from exc


class DriverProfileOut(BaseModel):
    user_id: uuid.UUID
    full_name: str | None
    date_of_birth: dt.date
    gender: str | None
    city_id: uuid.UUID
    emergency_contact_name: str | None
    emergency_contact_phone: str | None
    status: str
    status_reason: str | None
    created_at: dt.datetime
