"""Notifications and their templates (DOC-09 §3, FR-SYS-06, FR-SYS-12)."""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

CHANNELS = ("PUSH", "SMS", "EMAIL", "INBOX")
STATUSES = ("QUEUED", "SENT", "DELIVERED", "FAILED", "READ")


class NotificationTemplate(Base):
    __tablename__ = "notification_templates"
    __table_args__ = (
        UniqueConstraint("event_code", "channel", "language_code", "version"),
        CheckConstraint(one_of("channel", CHANNELS), name="channel"),
    )
    id: Mapped[UuidPk]
    event_code: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(Text)
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    title: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    updated_at: Mapped[UpdatedAt]


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(one_of("channel", CHANNELS), name="channel"),
        CheckConstraint(one_of("status", STATUSES), name="status"),
        Index(
            "ix_notifications_inbox",
            "user_id",
            text("created_at DESC"),
            postgresql_where=text("channel = 'INBOX'"),
        ),
        Index(
            "ix_notifications_queued",
            "created_at",
            postgresql_where=text("status = 'QUEUED'"),
        ),
    )
    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    recipient_phone: Mapped[str | None] = mapped_column(Text)
    event_code: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(Text)
    template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("notification_templates.id"))
    title: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'QUEUED'"))
    provider_message_id: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    error: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
