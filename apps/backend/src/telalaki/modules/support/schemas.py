"""Support requests and responses (API-050…054, API-093, API-310…314)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

UserTicketType = Literal[
    "GENERAL", "COMPLAINT", "DISPUTE", "PAYMENT", "ACCOUNT", "LOST_ITEM", "FEEDBACK"
]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TicketCreate(_In):
    ticket_type: UserTicketType
    category: str | None = Field(default=None, min_length=2, max_length=50)
    subject: str = Field(min_length=3, max_length=150)
    body: str = Field(min_length=1, max_length=4000)
    trip_id: uuid.UUID | None = None
    attachment_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)


class MessageIn(_In):
    body: str = Field(min_length=1, max_length=4000)
    attachment_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)


class LocationIn(_In):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=10_000)


class IncidentCreate(_In):
    incident_type: Literal["CARGO_DAMAGE", "CARGO_LOSS", "ACCIDENT", "SAFETY", "THEFT", "OTHER"]
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    description: str = Field(min_length=10, max_length=4000)
    occurred_at: dt.datetime | None = None
    location: LocationIn | None = None
    evidence_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class SosIn(_In):
    location: LocationIn
    note: str | None = Field(default=None, max_length=500)


class MessageOut(BaseModel):
    id: uuid.UUID
    author: Literal["ME", "SUPPORT", "SYSTEM"]
    body: str
    attachment_file_ids: list[uuid.UUID]
    created_at: dt.datetime


class TicketSummaryOut(BaseModel):
    id: uuid.UUID
    reference: str
    ticket_type: str
    subject: str
    status: str
    trip_id: uuid.UUID | None
    created_at: dt.datetime
    updated_at: dt.datetime


class TicketOut(TicketSummaryOut):
    category: str
    priority: str
    resolution_code: str | None
    resolution_note: str | None
    can_reply: bool
    messages: list[MessageOut]


class TicketsOut(BaseModel):
    items: list[TicketSummaryOut]
    next_cursor: str | None


# --- admin -------------------------------------------------------------------------------


class AdminMessageOut(BaseModel):
    id: uuid.UUID
    author_type: str
    author_id: uuid.UUID | None
    body: str
    is_internal: bool
    attachment_file_ids: list[uuid.UUID]
    created_at: dt.datetime


class IncidentOut(BaseModel):
    id: uuid.UUID
    ticket_id: uuid.UUID
    trip_id: uuid.UUID
    incident_type: str
    severity: str
    reported_by: str
    occurred_at: dt.datetime | None
    description: str
    evidence_file_ids: list[uuid.UUID]
    investigation_notes: str | None
    outcome: str | None
    compensation_santim: int | None
    driver_action: str | None
    closed_at: dt.datetime | None
    created_at: dt.datetime


class AdminTicketOut(BaseModel):
    id: uuid.UUID
    reference: str
    requester_id: uuid.UUID
    requester_role: str
    requester_name: str | None
    requester_phone: str
    trip_id: uuid.UUID | None
    trip_reference: str | None
    ticket_type: str
    category: str
    priority: str
    status: str
    subject: str
    assignee_id: uuid.UUID | None
    sla_due_at: dt.datetime | None
    sla_breached: bool
    resolution_code: str | None
    resolution_note: str | None
    resolved_at: dt.datetime | None
    created_at: dt.datetime
    updated_at: dt.datetime
    messages: list[AdminMessageOut] = Field(default_factory=list)
    incident: IncidentOut | None = None


class AdminTicketsOut(BaseModel):
    items: list[AdminTicketOut]
    next_cursor: str | None


class TicketPatch(_In):
    status: (
        Literal["IN_PROGRESS", "WAITING_ON_USER", "ESCALATED", "RESOLVED", "CLOSED", "REOPENED"]
        | None
    ) = None
    priority: Literal["LOW", "NORMAL", "HIGH", "URGENT"] | None = None
    assignee_id: uuid.UUID | None = None
    unassign: bool = False
    resolution_code: str | None = Field(default=None, max_length=40)
    resolution_note: str | None = Field(default=None, max_length=2000)


class AdminMessageIn(_In):
    body: str = Field(min_length=1, max_length=4000)
    is_internal: bool = False


class IncidentPatch(_In):
    investigation_notes: str | None = Field(default=None, max_length=8000)
    outcome: (
        Literal["NO_FAULT", "DRIVER_FAULT", "CUSTOMER_FAULT", "THIRD_PARTY", "INCONCLUSIVE"] | None
    ) = None
    compensation_santim: int | None = Field(default=None, ge=0, le=100_000_000)
    driver_action: Literal["NONE", "WARNING", "SUSPENSION", "DEACTIVATION"] | None = None
    close: bool = False


class RatingModerationIn(_In):
    is_hidden: bool
    reason: str = Field(min_length=3, max_length=300)
