"""Notification delivery (FR-SYS-06, FR-SYS-12).

The worker turns committed outbox events into notifications in each user's language:
in-app inbox entries are stored directly; SMS goes through the configured SMS provider
with one retry after 10 s (DOC-17 §5); the receiver (no account) gets SMS only; push
needs Firebase Cloud Messaging, which is not
configured yet, so push templates are skipped rather than pretended.
"""

import datetime as dt
import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from redis.asyncio import Redis
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import pubsub
from telalaki.core.outbox import OutboxEvent
from telalaki.integrations.sms.base import SmsSender
from telalaki.modules.identity.api import users_by_id
from telalaki.modules.notifications.models import Notification, NotificationTemplate
from telalaki.modules.notifications.routing import Message, ReceiverLinks, messages_for

log = logging.getLogger("telalaki.notifications")

BATCH = 100
MAX_EVENT_ATTEMPTS = 5
SMS_ATTEMPTS = 2  # DOC-17 §5: retry once
SMS_RETRY_AFTER = dt.timedelta(seconds=10)
_VARIABLE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
FALLBACK_LANGUAGE = {"am": "en", "en": "am"}


def render(text: str, variables: dict[str, str]) -> str:
    """Substitute ``{{name}}`` placeholders; nothing else is evaluated (sandboxed)."""
    return _VARIABLE.sub(lambda m: variables.get(m.group(1), ""), text)


@dataclass(frozen=True)
class Delivery:
    push_enabled: bool = False
    receiver: ReceiverLinks | None = None  # without it no receiver SMS is produced
    redis: Redis | None = None  # trip.status to WebSocket subscribers


async def _templates(
    session: AsyncSession, event_code: str, language: str
) -> list[NotificationTemplate]:
    """The newest active template per channel, in the language or its fallback."""
    for lang in (language, FALLBACK_LANGUAGE.get(language, "en")):
        rows = list(
            await session.scalars(
                select(NotificationTemplate)
                .where(
                    NotificationTemplate.event_code == event_code,
                    NotificationTemplate.language_code == lang,
                    NotificationTemplate.is_active.is_(True),
                )
                .order_by(NotificationTemplate.channel, NotificationTemplate.version.desc())
            )
        )
        newest: dict[str, NotificationTemplate] = {}
        for row in rows:
            newest.setdefault(row.channel, row)
        if newest:
            return list(newest.values())
    return []


async def _notify_receiver(session: AsyncSession, message: Message) -> int:
    """SMS only: the receiver has no account, inbox or push."""
    created = 0
    for template in await _templates(session, message.event_code, message.language or "am"):
        if template.channel != "SMS":
            continue
        session.add(
            Notification(
                user_id=None,
                recipient_phone=message.phone,
                event_code=message.event_code,
                channel="SMS",
                template_id=template.id,
                body=render(template.body, message.variables),
                data=message.data | {"app": message.app},
                status="QUEUED",
            )
        )
        created += 1
    return created


async def _notify(session: AsyncSession, message: Message, delivery: Delivery) -> int:
    if message.user_id is None:
        return await _notify_receiver(session, message)
    user = (await users_by_id(session, [message.user_id])).get(message.user_id)
    if user is None:
        return 0
    created = 0
    for template in await _templates(session, message.event_code, user.language_code):
        if template.channel == "PUSH" and not delivery.push_enabled:
            continue
        if template.channel == "EMAIL":
            continue  # no email events for app users yet
        session.add(
            Notification(
                user_id=user.id,
                recipient_phone=user.phone_e164 if template.channel == "SMS" else None,
                event_code=message.event_code,
                channel=template.channel,
                template_id=template.id,
                title=render(template.title, message.variables) if template.title else None,
                body=render(template.body, message.variables),
                data=message.data | {"app": message.app},
                status="SENT" if template.channel == "INBOX" else "QUEUED",
            )
        )
        created += 1
    return created


async def process_outbox(
    factory: Callable[[], AsyncSession], now: dt.datetime, delivery: Delivery = Delivery()
) -> int:
    """Turn pending outbox events into notifications; each event in its own savepoint so
    one bad event cannot hold back the others."""
    created = 0
    async with factory() as session:
        events = list(
            await session.scalars(
                select(OutboxEvent)
                .where(
                    OutboxEvent.processed_at.is_(None),
                    OutboxEvent.attempts < MAX_EVENT_ATTEMPTS,
                )
                .order_by(OutboxEvent.created_at)
                .limit(BATCH)
                .with_for_update(skip_locked=True)
            )
        )
        statuses: list[OutboxEvent] = []
        for event in events:
            try:
                async with session.begin_nested():
                    for message in await messages_for(session, event, delivery.receiver):
                        created += await _notify(session, message, delivery)
                event.processed_at = now
                if event.aggregate_type == "trip" and "to_status" in event.payload:
                    statuses.append(event)
            except Exception as exc:
                event.attempts += 1
                event.last_error = f"{type(exc).__name__}: {exc}"[:500]
                log.warning("outbox event failed", extra={"event_id": str(event.id)})
        await session.commit()
    for event in statuses:  # after commit: subscribers then read committed state over REST
        await pubsub.publish(
            delivery.redis,
            f"trip:{event.aggregate_id}",
            "trip.status",
            {
                "trip_id": str(event.aggregate_id),
                "status": event.payload["to_status"],
                "at": event.created_at.isoformat(),
            },
        )
    return created


async def send_queued_sms(
    factory: Callable[[], AsyncSession], sms: SmsSender | None, now: dt.datetime
) -> int:
    sent = 0
    async with factory() as session:
        rows = list(
            await session.scalars(
                select(Notification)
                .where(Notification.channel == "SMS", Notification.status == "QUEUED")
                .order_by(Notification.created_at)
                .limit(50)
                .with_for_update(skip_locked=True)
            )
        )
        for row in rows:
            if row.attempts and now - row.created_at < SMS_RETRY_AFTER * row.attempts:
                continue
            if sms is None or row.recipient_phone is None:
                row.status, row.error = "FAILED", "SMS provider not configured"
                continue
            try:
                row.provider_message_id = await sms.send(row.recipient_phone, row.body)
                row.status, row.error = "SENT", None
                sent += 1
            except Exception as exc:
                row.attempts += 1
                row.error = type(exc).__name__
                if row.attempts >= SMS_ATTEMPTS:
                    row.status = "FAILED"
            else:
                row.attempts += 1
        await session.commit()
    return sent


# --- inbox (API-024…026) -------------------------------------------------------------------


def _inbox(user_id: uuid.UUID, app: str):  # type: ignore[no-untyped-def]
    return (
        Notification.user_id == user_id,
        Notification.channel == "INBOX",
        Notification.data["app"].astext == app,
    )


async def inbox(
    session: AsyncSession,
    user_id: uuid.UUID,
    app: str,
    before: tuple[dt.datetime, uuid.UUID] | None,
    limit: int,
) -> tuple[list[Notification], int]:
    query = (
        select(Notification)
        .where(*_inbox(user_id, app))
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit + 1)
    )
    if before is not None:
        query = query.where(func.row(Notification.created_at, Notification.id) < func.row(*before))
    rows = list(await session.scalars(query))
    unread = await session.scalar(
        select(func.count()).where(*_inbox(user_id, app), Notification.read_at.is_(None))
    )
    return rows, unread or 0


async def mark_read(
    session: AsyncSession,
    user_id: uuid.UUID,
    app: str,
    notification_id: uuid.UUID | None,
    now: dt.datetime,
) -> int:
    query = (
        update(Notification)
        .where(*_inbox(user_id, app), Notification.read_at.is_(None))
        .values(read_at=now, status="READ")
    )
    if notification_id is not None:
        query = query.where(Notification.id == notification_id)
    result = await session.execute(query)
    await session.commit()
    return int(result.rowcount)  # type: ignore[attr-defined]


async def owns(
    session: AsyncSession, user_id: uuid.UUID, app: str, notification_id: uuid.UUID
) -> bool:
    found = await session.scalar(
        select(Notification.id).where(*_inbox(user_id, app), Notification.id == notification_id)
    )
    return found is not None
