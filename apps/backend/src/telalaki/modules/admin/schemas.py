import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL = r"^[^@\s]{1,64}@[^@\s]{1,253}\.[A-Za-z]{2,63}$"
TOKEN = Field(min_length=20, max_length=200)


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(_In):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class LoginOut(BaseModel):
    mfa_token: str
    expires_in: int


class MfaVerifyIn(_In):
    code: str | None = Field(default=None, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, max_length=20)


class SessionOut(BaseModel):
    session_token: str
    expires_at: dt.datetime
    idle_timeout_s: int


class StepUpIn(_In):
    code: str = Field(pattern=r"^\d{6}$")


class SetupStartIn(_In):
    invite_token: str = TOKEN
    password: str = Field(min_length=1, max_length=1024)


class SetupStartOut(BaseModel):
    otpauth_uri: str
    secret: str


class SetupFinishIn(_In):
    invite_token: str = TOKEN
    code: str = Field(pattern=r"^\d{6}$")


class RecoveryCodesOut(BaseModel):
    recovery_codes: list[str]


class ForgotIn(_In):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class ResetIn(_In):
    token: str = TOKEN
    password: str = Field(min_length=1, max_length=1024)


class RoleGrantIn(_In):
    role: str = Field(max_length=64)
    city_id: uuid.UUID | None = None


class RoleGrantOut(BaseModel):
    role: str
    name: str
    city_id: uuid.UUID | None


class AdminMeOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    roles: list[RoleGrantOut]
    permissions: list[str]
    session_expires_at: dt.datetime
    idle_timeout_s: int


class AdminInviteIn(_In):
    email: str = Field(max_length=254, pattern=EMAIL)
    full_name: str = Field(min_length=2, max_length=100)
    phone_e164: str | None = Field(default=None, pattern=r"^\+251[79]\d{8}$")
    roles: list[RoleGrantIn] = Field(min_length=1, max_length=10)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class AdminUpdateIn(_In):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    status: Literal["ACTIVE", "DEACTIVATED"] | None = None
    roles: list[RoleGrantIn] | None = Field(default=None, min_length=1, max_length=10)


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    status: str
    mfa_enabled: bool
    roles: list[RoleGrantOut]
    last_login_at: dt.datetime | None
    created_at: dt.datetime


class RoleOut(BaseModel):
    code: str
    name: str
    is_system: bool
    permissions: list[str]
