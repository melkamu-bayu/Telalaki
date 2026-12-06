"""Support tickets, messages and incidents (DOC-09 §3, FR-CUS-26/27, FR-DRV-22,
FR-ADM-SUP-01/02, DOC-15 §17/§18)."""

import datetime as dt
import uuid
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

ROLES = ("CUSTOMER", "DRIVER")
TICKET_TYPES = (
    "GENERAL", "COMPLAINT", "DISPUTE", "PAYMENT", "ACCOUNT", "SOS", "LOST_ITEM", "FEEDBACK",
)  # fmt: skip
PRIORITIES = ("LOW", "NORMAL", "HIGH", "URGENT")
STATUSES = (
    "OPEN", "IN_PROGRESS", "WAITING_ON_USER", "ESCALATED", "RESOLVED", "CLOSED", "REOPENED",
)  # fmt: skip
AUTHOR_TYPES = ("USER", "ADMIN", "SYSTEM")
INCIDENT_TYPES = ("CARGO_DAMAGE", "CARGO_LOSS", "ACCIDENT", "SAFETY", "THEFT", "OTHER")
SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
REPORTERS = ("CUSTOMER", "DRIVER", "ADMIN")
OUTCOMES = ("NO_FAULT", "DRIVER_FAULT", "CUSTOMER_FAULT", "THIRD_PARTY", "INCONCLUSIVE")
DRIVER_ACTIONS = ("NONE", "WARNING", "SUSPENSION", "DEACTIVATION")


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    __table_args__ = (
        CheckConstraint(one_of("requester_role", ROLES), name="requester_role"),
        CheckConstraint(one_of("ticket_type", TICKET_TYPES), name="ticket_type"),
        CheckConstraint(one_of("priority", PRIORITIES), name="priority"),
        CheckConstraint(one_of("status", STATUSES), name="status"),
        Index("ix_tickets_status", "status", "priority", "sla_due_at"),
        Index("ix_tickets_requester", "requester_id", text("created_at DESC")),
    )
    id: Mapped[UuidPk]
    reference: Mapped[str] = mapped_column(Text, unique=True)  # TK-000123
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    requester_role: Mapped[str] = mapped_column(Text)
    trip_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trips.id"))
    ticket_type: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(Text, server_default=text("'NORMAL'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'OPEN'"))
    subject: Mapped[str] = mapped_column(Text)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    sla_due_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_code: Mapped[str | None] = mapped_column(Text)
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class TicketMessage(Base):
    __tablename__ = "ticket_messages"
    __table_args__ = (
        CheckConstraint(one_of("author_type", AUTHOR_TYPES), name="author_type"),
        CheckConstraint("char_length(body) BETWEEN 1 AND 4000", name="body"),
        Index("ix_ticket_messages_ticket", "ticket_id", "created_at"),
    )
    id: Mapped[UuidPk]
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("support_tickets.id"))
    author_type: Mapped[str] = mapped_column(Text)
    author_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    body: Mapped[str] = mapped_column(Text)
    is_internal: Mapped[bool] = mapped_column(server_default=text("false"))
    attachment_file_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), server_default=text("'{}'")
    )
    created_at: Mapped[CreatedAt]


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(one_of("incident_type", INCIDENT_TYPES), name="incident_type"),
        CheckConstraint(one_of("severity", SEVERITIES), name="severity"),
        CheckConstraint(one_of("reported_by", REPORTERS), name="reported_by"),
        CheckConstraint("outcome IS NULL OR " + one_of("outcome", OUTCOMES), name="outcome"),
        CheckConstraint(
            "driver_action IS NULL OR " + one_of("driver_action", DRIVER_ACTIONS),
            name="driver_action",
        ),
    )
    id: Mapped[UuidPk]
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("support_tickets.id"), unique=True)
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id"))
    incident_type: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    reported_by: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    description: Mapped[str] = mapped_column(Text)
    evidence_file_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), server_default=text("'{}'")
    )
    investigation_notes: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(Text)
    compensation_santim: Mapped[int | None] = mapped_column(BigInteger)
    driver_action: Mapped[str | None] = mapped_column(Text)
    closed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
