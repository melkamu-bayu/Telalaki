import datetime as dt
import re
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from telalaki.core.names import clean_person_name
from telalaki.modules.identity.api import Language

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,253}\.[A-Za-z]{2,63}$")
VERSION = r"^[A-Za-z0-9._-]{1,32}$"


class CustomerProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(max_length=200)
    email: str | None = Field(default=None, max_length=254)
    language: Language | None = None
    accepted_terms_version: str = Field(pattern=VERSION)
    accepted_privacy_version: str = Field(pattern=VERSION)

    @field_validator("full_name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_person_name(value)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        if not EMAIL.fullmatch(value):
            raise ValueError("invalid email address")
        return value


class CustomerProfileOut(BaseModel):
    user_id: uuid.UUID
    full_name: str | None
    email: str | None
    language: str
    customer_type: str
    status: str
    created_at: dt.datetime
