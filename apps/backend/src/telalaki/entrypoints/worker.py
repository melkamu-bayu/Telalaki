"""Celery worker and beat scheduler (DOC-07 §7).

Queues: default, dispatch, notifications, payments, reports.
Run: ``celery -A telalaki.entrypoints.worker worker -Q default,...``.
"""

import asyncio
import datetime as dt
import logging
import uuid

from celery import Celery
from celery.schedules import crontab

from telalaki.core import db
from telalaki.core.config import Settings, check_public_urls, get_settings
from telalaki.core.redis import create_redis
from telalaki.entrypoints.finance import ModuleFinanceDirectory
from telalaki.integrations.sms.base import SmsConfigError, SmsSender
from telalaki.integrations.sms.factory import sms_sender_from_settings
from telalaki.integrations.storage import storage_from_settings
from telalaki.modules.bookings.api import trip_secrets_from_settings
from telalaki.modules.dispatch.api import tick as dispatch_tick
from telalaki.modules.drivers.api import end_due_suspensions
from telalaki.modules.ledger.api import reconcile, weekly_batch
from telalaki.modules.media.api import purge_stale_uploads
from telalaki.modules.notifications.api import (
    Delivery,
    ReceiverLinks,
    process_outbox,
    send_queued_sms,
)
from telalaki.modules.support.api import auto_close
from telalaki.modules.tracking.api import ensure_partitions

log = logging.getLogger("telalaki.worker")

QUEUES = ("default", "dispatch", "notifications", "payments", "reports")


def create_celery() -> Celery:
    settings = get_settings()
    if settings.redis_url is None:
        raise RuntimeError("REDIS_URL is required for worker and scheduler processes")
    check_public_urls(settings)
    url = settings.redis_url.get_secret_value()
    celery = Celery("telalaki", broker=url, backend=None)
    celery.conf.update(
        task_default_queue="default",
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        broker_connection_retry_on_startup=True,
        beat_schedule={
            # DOC-17 §8: uploads never attached are deleted after 24 h.
            "media-purge-stale-uploads": {"task": "media.purge_stale_uploads", "schedule": 3600},
            # TC-ADM-015: temporary driver suspensions end by themselves.
            "drivers-end-due-suspensions": {
                "task": "drivers.end_due_suspensions",
                "schedule": 300,
            },
            # DOC-15 §6: offers last 20 s; a tick every 2 s sends, expires and widens them.
            # A tick not started within 2 s is dropped rather than piling up.
            "dispatch-tick": {
                "task": "dispatch.tick",
                "schedule": 2.0,
                "options": {"queue": "dispatch", "expires": 2},
            },
            # FR-SYS-06: committed events become notifications within seconds.
            "notifications-dispatch": {
                "task": "notifications.dispatch",
                "schedule": 5.0,
                "options": {"queue": "notifications", "expires": 5},
            },
            # DOC-09 §5: monthly GPS track partitions exist 3 months ahead.
            "tracking-partitions": {"task": "tracking.partitions", "schedule": 86400},
            # DOC-15 §17: idle and resolved tickets close by themselves.
            "support-auto-close": {"task": "support.auto_close", "schedule": 3600},
            # DOC-16 §10: weekly payout batch, Monday 06:00 Addis Ababa (03:00 UTC).
            "ledger-weekly-payouts": {
                "task": "ledger.weekly_payouts",
                "schedule": crontab(hour=3, minute=0, day_of_week=1),
                "options": {"queue": "reports"},
            },
            # DOC-16 §11: nightly ledger check, 02:00 Addis Ababa (23:00 UTC).
            "ledger-reconcile": {
                "task": "ledger.reconcile",
                "schedule": crontab(hour=23, minute=0),
                "options": {"queue": "reports"},
            },
        },
    )

    @celery.task(name="system.ping")  # type: ignore[untyped-decorator]
    def ping() -> str:
        return "pong"

    @celery.task(name="media.purge_stale_uploads")  # type: ignore[untyped-decorator]
    def purge_uploads() -> int:
        return asyncio.run(_purge_uploads(settings))

    @celery.task(name="drivers.end_due_suspensions")  # type: ignore[untyped-decorator]
    def end_suspensions() -> int:
        return asyncio.run(_end_suspensions(settings))

    @celery.task(name="dispatch.tick")  # type: ignore[untyped-decorator]
    def dispatch() -> int:
        return asyncio.run(_dispatch(settings))

    @celery.task(name="notifications.dispatch")  # type: ignore[untyped-decorator]
    def notify() -> int:
        return asyncio.run(_notify(settings))

    @celery.task(name="tracking.partitions")  # type: ignore[untyped-decorator]
    def track_partitions() -> int:
        return asyncio.run(_track_partitions(settings))

    @celery.task(name="support.auto_close")  # type: ignore[untyped-decorator]
    def close_tickets() -> int:
        return asyncio.run(_close_tickets(settings))

    @celery.task(name="ledger.reconcile")  # type: ignore[untyped-decorator]
    def reconcile_ledger() -> bool:
        return asyncio.run(_reconcile(settings))

    @celery.task(name="ledger.weekly_payouts")  # type: ignore[untyped-decorator]
    def weekly_payouts() -> str | None:
        return asyncio.run(_weekly_payouts(settings))

    return celery


async def _weekly_payouts(settings: Settings) -> str | None:
    engine = db.create_engine(settings.database_url.get_secret_value())
    directory = ModuleFinanceDirectory()
    try:
        async with db.create_session_factory(engine)() as session:

            async def held_for(ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
                return await directory.held_earnings(session, ids)

            batch = await weekly_batch(session, held_for, dt.datetime.now(dt.UTC))
            return str(batch.id) if batch else None
    finally:
        await engine.dispose()


def _sms(settings: Settings) -> SmsSender | None:
    try:
        return sms_sender_from_settings(settings)
    except SmsConfigError:
        return None  # recorded as FAILED on each SMS, never pretended as sent


async def _notify(settings: Settings) -> int:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        factory = db.create_session_factory(engine)
        now = dt.datetime.now(dt.UTC)
        redis = create_redis(settings.redis_url.get_secret_value()) if settings.redis_url else None
        delivery = Delivery(
            receiver=ReceiverLinks(
                trip_secrets_from_settings(settings), settings.public_tracking_base_url
            ),
            redis=redis,
        )
        try:
            created = await process_outbox(factory, now, delivery)
        finally:
            if redis is not None:
                await redis.aclose()
        await send_queued_sms(factory, _sms(settings), now)
        return created
    finally:
        await engine.dispose()


async def _track_partitions(settings: Settings) -> int:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            return await ensure_partitions(session)
    finally:
        await engine.dispose()


async def _close_tickets(settings: Settings) -> int:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            return await auto_close(session, dt.datetime.now(dt.UTC))
    finally:
        await engine.dispose()


async def _reconcile(settings: Settings) -> bool:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            result = await reconcile(session)
    finally:
        await engine.dispose()
    if not result.ok:
        log.error(
            "ledger reconciliation failed",
            extra={
                "unbalanced_transactions": [str(i) for i in result.unbalanced_transactions],
                "balance_mismatches": [str(i) for i in result.balance_mismatches],
            },
        )
    return result.ok


async def _dispatch(settings: Settings) -> int:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        result = await dispatch_tick(db.create_session_factory(engine))
        return len(result.outcomes)
    finally:
        await engine.dispose()


async def _end_suspensions(settings: Settings) -> int:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            return await end_due_suspensions(session)
    finally:
        await engine.dispose()


async def _purge_uploads(settings: Settings) -> int:
    storage = storage_from_settings(settings)
    if storage is None:
        return 0
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            return await purge_stale_uploads(session, storage)
    finally:
        await engine.dispose()


app = create_celery()
