"""Inbox responses (API-024)."""

import datetime as dt
import uuid
from typing import Any

from pydantic import BaseModel


class NotificationOut(BaseModel):
    id: uuid.UUID
    event_code: str
    title: str | None
    body: str
    data: dict[str, Any]
    read: bool
    created_at: dt.datetime


class InboxOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int
    next_cursor: str | None


class ReadOut(BaseModel):
    updated: int
