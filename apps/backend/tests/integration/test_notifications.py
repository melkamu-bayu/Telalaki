"""Notifications (M6.3, FR-SYS-06/12): outbox events become inbox entries and SMS in the
user's language; the inbox API (API-024…026) is private to its owner and app."""

import datetime as dt
import uuid
from collections.abc import AsyncIterator, Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.modules.notifications.api import process_outbox, send_queued_sms
from tests.integration.auth_helpers import AuthEnv
from tests.integration.test_ratings_and_insights import _completed
from tests.integration.test_trip_progress import env as env

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory() -> AsyncIterator[Callable[[], AsyncSession]]:
    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        yield db.create_session_factory(engine)
    finally:
        await engine.dispose()


class CapturingSms:
    """Stands in for the SMS provider; records what would be sent."""

    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[str, str]] = []
        self.fail = fail

    async def send(self, phone_e164: str, text: str) -> str:
        if self.fail:
            raise ConnectionError("provider down")
        self.sent.append((phone_e164, text))
        return f"msg-{len(self.sent)}"


async def test_trip_events_reach_the_customer_inbox_in_their_language(
    env: AuthEnv, factory: Callable[[], AsyncSession]
) -> None:
    async with env.client() as c:
        d, _, customer, trip_id, view = await _completed(env, c)
        await process_outbox(factory, dt.datetime.now(dt.UTC))

        r = await c.get("/v1/notifications", headers=customer)
        assert r.status_code == 200
        inbox = r.json()
        codes = [n["event_code"] for n in reversed(inbox["items"])]
        assert codes == [
            "trip.driver_assigned", "trip.driver_arrived", "trip.picked_up",
            "trip.arrived_dropoff", "trip.delivered", "payment.succeeded",
        ]  # fmt: skip
        assert inbox["unread_count"] == 6
        paid = inbox["items"][0]
        assert view["reference"] in paid["body"]
        assert "{{" not in paid["body"]
        assert "ብር" in paid["body"]  # Amharic is the default language
        assert paid["data"] == {"trip_id": trip_id}

        # The driver's inbox is separate, and nobody else can mark these read.
        assert (await c.get("/v1/notifications", headers=d.auth)).json()["items"] == []
        r = await c.post(f"/v1/notifications/{paid['id']}/read", headers=d.auth)
        assert r.status_code == 404
        r = await c.post(f"/v1/notifications/{paid['id']}/read", headers=customer)
        assert r.json() == {"updated": 1}
        assert (await c.get("/v1/notifications", headers=customer)).json()["unread_count"] == 5
        r = await c.post("/v1/notifications/read-all", headers=customer)
        assert r.json() == {"updated": 5}
        page = (await c.get("/v1/notifications?limit=4", headers=customer)).json()
        assert len(page["items"]) == 4
        rest = await c.get(f"/v1/notifications?cursor={page['next_cursor']}", headers=customer)
        assert len(rest.json()["items"]) == 2

        # Processed once: running again adds nothing.
        await process_outbox(factory, dt.datetime.now(dt.UTC))
        assert len((await c.get("/v1/notifications", headers=customer)).json()["items"]) == 6
        assert (await c.get("/v1/notifications")).status_code == 401


async def test_driver_sms_is_sent_once_and_failures_are_recorded(
    env: AuthEnv, factory: Callable[[], AsyncSession]
) -> None:
    async with env.client() as c:
        d, driver_id, _, _, _ = await _completed(env, c)
    driver = uuid.UUID(driver_id)
    await env.db.execute("UPDATE users SET language_code = 'en' WHERE id = $1", driver)
    for event in ("driver.approved", "driver.suspended"):
        await env.db.execute(
            "INSERT INTO outbox_events (id, aggregate_type, aggregate_id, event_type, payload)"
            " VALUES ($1, 'driver', $2, $3, '{}')",
            uuid.uuid4(),
            driver,
            event,
        )
    await process_outbox(factory, dt.datetime.now(dt.UTC))
    sms = await env.db.fetch(
        "SELECT event_code, body, status FROM notifications WHERE user_id = $1 AND channel = 'SMS'"
        " ORDER BY created_at",
        driver,
    )
    assert [(r["event_code"], r["status"]) for r in sms] == [
        ("application.approved", "QUEUED"),
        ("account.suspended", "QUEUED"),
    ]
    assert sms[0]["body"] == "Welcome to Telalaki! You can now go online."

    provider = CapturingSms(fail=True)
    await send_queued_sms(factory, provider, dt.datetime.now(dt.UTC))
    later = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=11)
    working = CapturingSms()
    await send_queued_sms(factory, working, later)  # the retry succeeds
    phone = await env.db.fetchval("SELECT phone_e164 FROM users WHERE id = $1", driver)
    assert [p for p, _ in working.sent if p == phone] == [phone, phone]
    statuses = await env.db.fetch(
        "SELECT status, attempts, provider_message_id FROM notifications"
        " WHERE user_id = $1 AND channel = 'SMS'",
        driver,
    )
    assert {(r["status"], r["attempts"]) for r in statuses} == {("SENT", 2)}

    await env.db.execute(
        "INSERT INTO outbox_events (id, aggregate_type, aggregate_id, event_type, payload)"
        " VALUES ($1, 'driver', $2, 'driver.reactivated', '{}')",
        uuid.uuid4(),
        driver,
    )
    await process_outbox(factory, dt.datetime.now(dt.UTC))
    await send_queued_sms(factory, None, dt.datetime.now(dt.UTC))  # no provider configured
    failed = await env.db.fetchrow(
        "SELECT status, error FROM notifications WHERE user_id = $1 AND channel = 'SMS'"
        " AND event_code = 'account.reactivated'",
        driver,
    )
    assert dict(failed) == {"status": "FAILED", "error": "SMS provider not configured"}
    inbox = (await env.db.fetchval(
        "SELECT count(*) FROM notifications WHERE user_id = $1 AND channel = 'INBOX'"
        " AND data->>'app' = 'DRIVER'",
        driver,
    ))  # fmt: skip
    assert inbox == 3
    assert d  # the driver signed in through the real flow


async def test_a_broken_event_is_retried_without_blocking_others(
    env: AuthEnv, factory: Callable[[], AsyncSession]
) -> None:
    async with env.client() as c:
        _, driver_id, _, _, _ = await _completed(env, c)
    driver = uuid.UUID(driver_id)
    bad, good = uuid.uuid4(), uuid.uuid4()
    await env.db.execute(
        "INSERT INTO outbox_events (id, aggregate_type, aggregate_id, event_type, payload)"
        " VALUES ($1, 'driver', $3, 'wallet.blocked', '{}'),"
        " ($2, 'driver', $3, 'wallet.below_warning', '{\"owed_santim\": 160000}')",
        bad,
        good,
        driver,
    )
    await process_outbox(factory, dt.datetime.now(dt.UTC))
    rows = {
        r["id"]: r
        for r in await env.db.fetch(
            "SELECT id, processed_at, attempts, last_error FROM outbox_events WHERE id = ANY($1)",
            [bad, good],
        )
    }
    assert rows[bad]["processed_at"] is None
    assert rows[bad]["attempts"] == 1
    assert "KeyError" in rows[bad]["last_error"]
    assert rows[good]["processed_at"] is not None
    body = await env.db.fetchval(
        "SELECT body FROM notifications WHERE user_id = $1 AND event_code = 'wallet.below_warning'"
        " AND channel = 'INBOX'",
        driver,
    )
    assert "1,600.00" in body
    await env.db.execute("DELETE FROM outbox_events WHERE id = $1", bad)
