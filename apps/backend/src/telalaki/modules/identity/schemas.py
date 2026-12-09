"""Request/response bodies for the customer/driver auth API (DOC-10 §10.1)."""

import datetime as dt
import re
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from telalaki.core.names import clean_person_name
from telalaki.core.security.jwt import App

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,253}\.[A-Za-z]{2,63}$")

Language = Literal["am", "en"]
Platform = Literal["ANDROID", "IOS"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OtpRequestIn(_In):
    phone: str = Field(min_length=9, max_length=20)
    app: App
    language: Language | None = None


class OtpChallengeOut(BaseModel):
    challenge_id: uuid.UUID
    expires_in: int
    resend_after: int


class DeviceIn(_In):
    install_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    platform: Platform
    model: str | None = Field(default=None, max_length=100)
    os_version: str | None = Field(default=None, max_length=50)
    app_version: str | None = Field(default=None, max_length=30)
    push_token: str | None = Field(default=None, max_length=4096)


class OtpVerifyIn(_In):
    challenge_id: uuid.UUID
    code: str = Field(pattern=r"^\d{6}$")
    device: DeviceIn


class CodeConfirmIn(_In):
    challenge_id: uuid.UUID
    code: str = Field(pattern=r"^\d{6}$")


class RefreshIn(_In):
    refresh_token: str = Field(min_length=20, max_length=200)


class UserOut(BaseModel):
    id: uuid.UUID
    phone: str
    full_name: str | None
    email: str | None
    language: str
    status: str
    profile_photo_id: uuid.UUID | None = None


class TokensOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["Bearer"] = "Bearer"  # noqa: S105 - OAuth token type, not a secret
    expires_in: int
    user: UserOut
    profile_status: str


class MeOut(BaseModel):
    user: UserOut
    app: App
    profile_status: str


class SessionOut(BaseModel):
    id: uuid.UUID  # stable across refresh-token rotation (the session family)
    app: App
    platform: str | None
    model: str | None
    app_version: str | None
    signed_in_at: dt.datetime
    last_refreshed_at: dt.datetime
    current: bool


class DeviceUpdateIn(_In):
    push_token: str | None = Field(default=None, max_length=4096)
    app_version: str | None = Field(default=None, max_length=30)
    os_version: str | None = Field(default=None, max_length=50)
    model: str | None = Field(default=None, max_length=100)


class DeletionRequestOut(BaseModel):
    status: Literal["DELETION_REQUESTED"] = "DELETION_REQUESTED"


class MePatch(BaseModel):
    """API-006: only the fields sent change. ``email`` "" or null removes it;
    ``profile_photo_id`` null removes the photo."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=254)
    language: Language | None = None
    profile_photo_id: uuid.UUID | None = None

    @field_validator("full_name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_person_name(value)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if not EMAIL.fullmatch(value):
            raise ValueError("invalid email address")
        return value

    @model_validator(mode="after")
    def _required(self) -> "MePatch":
        for key in ("full_name", "language"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError(f"{key} cannot be empty")
        return self
