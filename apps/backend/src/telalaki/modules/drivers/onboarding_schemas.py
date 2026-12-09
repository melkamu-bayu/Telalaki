"""Driver onboarding bodies (API-062…065, API-071)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from telalaki.core.names import clean_person_name
from telalaki.core.phone import InvalidPhoneError, normalize_et_mobile

DriverDocType = Literal[
    "NATIONAL_ID", "PASSPORT", "DRIVING_LICENCE", "TIN_CERTIFICATE", "POLICE_CLEARANCE",
    "OPERATOR_LICENCE", "OTHER",
]  # fmt: skip


class DriverProfilePatch(BaseModel):
    """API-062. Name, birth date and city are checked against the ID by the officer and are
    changed through support, not here."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    selfie_file_id: uuid.UUID | None = None  # DS-06 live selfie (purpose DRIVER_SELFIE)
    gender: Literal["FEMALE", "MALE", "UNDISCLOSED"] | None = None
    emergency_contact_name: str | None = Field(default=None, max_length=200)
    emergency_contact_phone: str | None = Field(default=None, max_length=20)

    @field_validator("emergency_contact_name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_person_name(value)

    @field_validator("emergency_contact_phone")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return normalize_et_mobile(value)
        except InvalidPhoneError as exc:
            raise ValueError("Ethiopian mobile number required") from exc


class DriverDocumentIn(BaseModel):
    """API-065. Identity document numbers are not collected here: the officer reads them from
    the images, so they are never stored in plain text (DOC-18 PII rules)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    doc_type: DriverDocType
    front_file_id: uuid.UUID
    back_file_id: uuid.UUID | None = None
    document_number: str | None = Field(default=None, min_length=1, max_length=40)
    licence_class: str | None = Field(default=None, min_length=1, max_length=10)
    issued_on: dt.date | None = None
    expires_on: dt.date | None = None


class DriverDocumentOut(BaseModel):
    id: uuid.UUID
    doc_type: str
    status: str
    has_back: bool
    expires_on: dt.date | None
    rejection_code: str | None
    rejection_note: str | None
    created_at: dt.datetime


class DriverDocumentsOut(BaseModel):
    items: list[DriverDocumentOut]


ItemStatus = Literal["MISSING", "PROVIDED", "PENDING", "APPROVED", "REJECTED", "EXPIRED"]


class ChecklistItem(BaseModel):
    # SELFIE, IDENTITY, DRIVING_LICENCE, VEHICLE, VEHICLE_DOCUMENT:<type>, VEHICLE_PHOTO:<angle>
    key: str
    required: bool
    status: ItemStatus
    rejection_code: str | None = None
    rejection_note: str | None = None
    expires_on: dt.date | None = None


class OnboardingOut(BaseModel):
    """API-063 (DS-05, DS-11, DS-12)."""

    status: str  # driver status
    status_reason: str | None
    vehicle_id: uuid.UUID | None
    items: list[ChecklistItem]
    can_submit: bool
