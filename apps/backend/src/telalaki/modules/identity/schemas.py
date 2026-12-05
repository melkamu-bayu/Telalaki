"""Request/response bodies for the customer/driver auth API (DOC-10 §10.1)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from telalaki.core.security.jwt import App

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
