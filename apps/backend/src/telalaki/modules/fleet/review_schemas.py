"""Staff review of vehicles (API-240…244) and the shared review vocabulary."""

import datetime as dt
import uuid
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from telalaki.modules.fleet.onboarding_schemas import VehicleOut
from telalaki.modules.media.api import DownloadUrlOut

# DOC-15 §4 and DOC-25 §4: every rejection carries one of these; the driver app shows a
# localised explanation for the code and the officer's plain-language note.
ReasonCode = Literal[
    "BLURRY_IMAGE", "EXPIRED", "MISMATCH", "INVALID_CATEGORY", "SUSPECTED_FRAUD", "OTHER"
]
Decision = Literal["APPROVE", "REJECT"]
VehicleStatusFilter = Literal["PENDING", "APPROVED", "REJECTED", "SUSPENDED", "RETIRED"]


def format_reason(code: str, note: str | None) -> str:
    """``status_reason`` of drivers and vehicles: ``CODE`` or ``CODE: note``."""
    return f"{code}: {note}" if note else code


def split_reason(reason: str | None) -> tuple[str | None, str | None]:
    if not reason:
        return None, None
    code, _, note = reason.partition(": ")
    return code, note or None


class _Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Decision
    reason_code: ReasonCode | None = None
    note: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def _reason(self) -> Self:
        if self.decision == "REJECT" and self.reason_code is None:
            raise ValueError("reason_code is required to reject")
        if self.decision == "APPROVE" and self.reason_code is not None:
            raise ValueError("reason_code is only for rejections")
        if self.reason_code == "OTHER" and not self.note:
            raise ValueError("note is required with reason OTHER")
        return self


class DocumentReviewIn(_Decision):
    """Per-document decision. On approval the officer confirms or corrects the expiry date."""

    expires_on: dt.date | None = None


class VehicleReviewIn(_Decision):
    """On approval the officer may correct the declared values against the photos (DOC-25 §4)."""

    capacity_kg: int | None = Field(default=None, gt=0, le=100_000)
    cargo_length_cm: int | None = Field(default=None, gt=0, le=2_000)
    cargo_width_cm: int | None = Field(default=None, gt=0, le=500)
    cargo_height_cm: int | None = Field(default=None, gt=0, le=500)
    has_weather_cover: bool | None = None


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=3, max_length=500)


class ReviewDocumentOut(BaseModel):
    id: uuid.UUID
    doc_type: str
    status: str
    document_number: str | None
    issued_on: dt.date | None = None
    expires_on: dt.date | None
    rejection_code: str | None
    rejection_note: str | None
    reviewed_by: uuid.UUID | None
    reviewed_at: dt.datetime | None
    created_at: dt.datetime
    files: dict[str, DownloadUrlOut | None]  # side (FRONT, BACK) -> signed view link


class ReviewPhotoOut(BaseModel):
    angle: str
    file: DownloadUrlOut | None


class AdminVehicleOut(VehicleOut):
    driver_id: uuid.UUID
    reason_code: str | None
    reason_note: str | None
    approved_at: dt.datetime | None
    created_at: dt.datetime
    next_expiry: dt.date | None  # earliest expiry of its approved documents


class AdminVehiclesOut(BaseModel):
    items: list[AdminVehicleOut]
    total: int


class AdminVehicleDetailOut(AdminVehicleOut):
    review_documents: list[ReviewDocumentOut]  # newest first, superseded included
    review_photos: list[ReviewPhotoOut]
