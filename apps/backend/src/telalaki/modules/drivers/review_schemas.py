"""Staff driver review and account actions (API-230…238)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from telalaki.modules.drivers.onboarding_schemas import ChecklistItem
from telalaki.modules.fleet.api import (
    AdminVehicleDetailOut,
    DocumentReviewIn,
    ReasonCode,
    ReasonIn,
    ReviewDocumentOut,
)
from telalaki.modules.media.api import DownloadUrlOut


class DriverDocumentReviewIn(DocumentReviewIn):
    """For the driving licence the officer confirms or corrects number and class (DOC-25 §4)."""

    document_number: str | None = Field(default=None, min_length=1, max_length=40)
    licence_class: str | None = Field(default=None, min_length=1, max_length=10)


class RejectApplicationIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason_code: ReasonCode
    note: str | None = Field(default=None, min_length=1, max_length=500)


class RequestChangesIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str | None = Field(default=None, min_length=1, max_length=500)


class SuspendIn(ReasonIn):
    until: dt.datetime | None = None  # None: until reactivated (FR-ADM-DRV-03)


class DriverRow(BaseModel):
    id: uuid.UUID
    full_name: str | None
    phone_masked: str
    city_id: uuid.UUID
    status: str
    is_online: bool
    submitted_at: dt.datetime | None
    sla_due_at: dt.datetime | None  # 48 h after submission while under review (OBJ-7)
    suspended_until: dt.datetime | None
    created_at: dt.datetime


class DriversOut(BaseModel):
    items: list[DriverRow]
    total: int


class HistoryOut(BaseModel):
    from_status: str | None
    to_status: str
    reason: str | None
    actor_type: str
    actor_id: uuid.UUID | None
    created_at: dt.datetime


class DriverDetailOut(DriverRow):
    date_of_birth: dt.date
    gender: str | None
    emergency_contact_name: str | None
    emergency_contact_phone_masked: str | None
    licence_number: str | None
    licence_class: str | None
    licence_expiry: dt.date | None
    reason_code: str | None
    reason_note: str | None
    approved_at: dt.datetime | None
    active_vehicle_id: uuid.UUID | None
    selfie: DownloadUrlOut | None
    # ID and passport images need pii.view_restricted; without it their links are omitted.
    restricted_hidden: bool
    documents: list[ReviewDocumentOut]  # newest first, superseded included
    vehicles: list[AdminVehicleDetailOut]
    checklist: list[ChecklistItem]
    can_approve: bool
    history: list[HistoryOut]


DriverStatusFilter = Literal[
    "REGISTERED", "PENDING_REVIEW", "CHANGES_REQUESTED", "ACTIVE", "SUSPENDED", "REJECTED",
    "DEACTIVATED",
]  # fmt: skip
