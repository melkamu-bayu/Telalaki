"""Support (M6.4): tickets for customers and drivers (API-051…054), incidents (API-050),
SOS (API-093), the agent desk with the DOC-15 §17 workflow, internal notes, incidents and
rating moderation (API-310…314), city scope, and the cash-mismatch ticket."""

import datetime as dt
import uuid
from collections.abc import AsyncIterator

import pytest

from tests.integration.test_dispatch import _driver
from tests.integration.test_driver_review import Env, _staff
from tests.integration.test_driver_review import env as env
from tests.integration.test_quotes import _customer
from tests.integration.test_ratings_and_insights import _completed
from tests.integration.test_trip_progress import AT_DROPOFF, _assigned, _event, _to_dropoff
from tests.integration.test_trips import _key

pytestmark = pytest.mark.integration


@pytest.fixture
async def other_city(env: Env) -> AsyncIterator[uuid.UUID]:
    city = uuid.uuid4()
    await env.auth.db.execute(
        "INSERT INTO cities (id, country_code, name_en, name_am, center, is_active)"
        " VALUES ($1, 'ET', 'Test City', 'ሙከራ',"
        " ST_GeogFromText('SRID=4326;POINT(39.47 8.54)'), true)",
        city,
    )
    try:
        yield city
    finally:
        await env.auth.db.execute("DELETE FROM admin_user_roles WHERE city_id = $1", city)
        await env.auth.db.execute("DELETE FROM cities WHERE id = $1", city)


async def test_customer_ticket_conversation_with_an_agent(env: Env) -> None:
    async with env.auth.client() as c:
        customer = await _customer(env.auth, c)
        stranger = await _customer(env.auth, c)
        r = await c.post(
            "/v1/support/tickets",
            headers=customer,
            json={
                "ticket_type": "GENERAL",
                "subject": "Business account",
                "body": "How do I open one?",
            },
        )
        assert r.status_code == 201, r.text
        ticket = r.json()
        assert ticket["reference"].startswith("TK-")
        assert (ticket["status"], ticket["priority"], ticket["can_reply"]) == (
            "OPEN",
            "NORMAL",
            True,
        )
        assert [m["author"] for m in ticket["messages"]] == ["ME"]
        tid = ticket["id"]
        assert (await c.get(f"/v1/support/tickets/{tid}", headers=stranger)).status_code == 404
        r = await c.post(
            "/v1/support/tickets",
            headers=customer,
            json={
                "ticket_type": "GENERAL",
                "subject": "x" * 3,
                "body": "b",
                "trip_id": str(uuid.uuid4()),
            },
        )
        assert r.status_code == 422  # not the customer's trip

        agent = await _staff(env, c, "SUPPORT_AGENT")
        queue = (await agent.get("/support/tickets", view="unassigned")).json()["items"]
        row = next(t for t in queue if t["id"] == tid)
        assert row["requester_phone"].count("*") >= 4  # masked in the queue
        assert row["sla_breached"] is False

        r = await agent.post(
            f"/support/tickets/{tid}/messages", {"body": "Checking", "is_internal": True}
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "OPEN"  # an internal note is not a response
        r = await agent.post(f"/support/tickets/{tid}/messages", {"body": "Please send your TIN."})
        assert r.json()["status"] == "IN_PROGRESS"
        assert r.json()["sla_due_at"] is None
        r = await c.patch(
            f"/v1/admin/support/tickets/{tid}", headers=agent.h, json={"status": "WAITING_ON_USER"}
        )
        assert r.json()["status"] == "WAITING_ON_USER"

        mine = (await c.get(f"/v1/support/tickets/{tid}", headers=customer)).json()
        assert [m["author"] for m in mine["messages"]] == ["ME", "SUPPORT"]  # no internal note
        r = await c.post(
            f"/v1/support/tickets/{tid}/messages", headers=customer, json={"body": "TIN 123"}
        )
        assert r.json()["status"] == "IN_PROGRESS"

        r = await c.patch(
            f"/v1/admin/support/tickets/{tid}", headers=agent.h, json={"status": "RESOLVED"}
        )
        assert r.status_code == 422  # a resolution code is required
        r = await c.patch(
            f"/v1/admin/support/tickets/{tid}",
            headers=agent.h,
            json={
                "status": "RESOLVED",
                "resolution_code": "INFORMATION_PROVIDED",
                "resolution_note": "Sent",
            },
        )
        assert r.json()["status"] == "RESOLVED"
        r = await c.patch(
            f"/v1/admin/support/tickets/{tid}", headers=agent.h, json={"status": "ESCALATED"}
        )
        assert r.status_code == 409

        # The customer disagrees within 3 days: reopened.
        r = await c.post(
            f"/v1/support/tickets/{tid}/messages", headers=customer, json={"body": "Not yet"}
        )
        assert r.json()["status"] == "REOPENED"
        listed = (await c.get("/v1/support/tickets", headers=customer)).json()["items"]
        assert [t["id"] for t in listed] == [tid]

    audit = await env.auth.db.fetch(
        "SELECT action FROM audit_logs WHERE entity_id = $1 ORDER BY id", tid
    )
    assert [a["action"] for a in audit] == [
        "ticket.note_added", "ticket.replied", "ticket.updated", "ticket.updated",
    ]  # fmt: skip
    replied = await env.auth.db.fetchval(
        "SELECT count(*) FROM outbox_events"
        " WHERE aggregate_id = $1 AND event_type = 'ticket.replied'",
        uuid.UUID(tid),
    )
    assert replied == 1


async def test_tickets_close_automatically(env: Env) -> None:
    from telalaki.core import db
    from telalaki.core.config import get_settings
    from telalaki.modules.support.api import auto_close

    async with env.auth.client() as c:
        customer = await _customer(env.auth, c)
        r = await c.post(
            "/v1/support/tickets",
            headers=customer,
            json={"ticket_type": "FEEDBACK", "subject": "Great app", "body": "Thanks"},
        )
        assert r.json()["priority"] == "LOW"
        tid = uuid.UUID(r.json()["id"])
    await env.auth.db.execute(
        "UPDATE support_tickets SET status = 'WAITING_ON_USER', updated_at = $2 WHERE id = $1",
        tid,
        dt.datetime.now(dt.UTC) - dt.timedelta(days=8),
    )
    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            assert await auto_close(session, dt.datetime.now(dt.UTC)) >= 1
    finally:
        await engine.dispose()
    assert (
        await env.auth.db.fetchval("SELECT status FROM support_tickets WHERE id = $1", tid)
        == "CLOSED"
    )
    async with env.auth.client() as c:
        r = await c.post(
            f"/v1/support/tickets/{tid}/messages", headers=customer, json={"body": "hi"}
        )
        assert r.status_code == 409
        assert r.json()["code"] == "TICKET_CLOSED"


async def test_incident_report_and_investigation(env: Env, other_city: uuid.UUID) -> None:
    async with env.auth.client() as c:
        d, driver_id, customer, trip_id, _ = await _completed(env.auth, c)
        r = await c.post(
            f"/v1/trips/{trip_id}/incidents",
            headers=customer,
            json={
                "incident_type": "CARGO_DAMAGE",
                "severity": "HIGH",
                "description": "The sofa leg is broken",
            },
        )
        assert r.status_code == 201, r.text
        ticket = r.json()
        assert (ticket["ticket_type"], ticket["priority"]) == ("DISPUTE", "HIGH")
        stranger = await _customer(env.auth, c)
        r = await c.post(
            f"/v1/trips/{trip_id}/incidents",
            headers=stranger,
            json={"incident_type": "OTHER", "description": "Not my trip at all"},
        )
        assert r.status_code == 404

        agent = await _staff(env, c, "SUPPORT_AGENT")
        detail = (await agent.get(f"/support/tickets/{ticket['id']}")).json()
        assert detail["trip_reference"] is not None
        assert "*" not in detail["requester_phone"]
        incident = detail["incident"]
        assert incident["reported_by"] == "CUSTOMER"
        r = await c.patch(
            f"/v1/admin/support/incidents/{incident['id']}", headers=agent.h, json={"close": True}
        )
        assert r.status_code == 422  # outcome first
        r = await c.patch(
            f"/v1/admin/support/incidents/{incident['id']}",
            headers=agent.h,
            json={"investigation_notes": "Damage visible at delivery", "outcome": "DRIVER_FAULT",
                  "compensation_santim": 150000, "driver_action": "WARNING", "close": True},
        )  # fmt: skip
        assert r.status_code == 200, r.text
        assert r.json()["closed_at"] is not None
        r = await c.patch(
            f"/v1/admin/support/incidents/{incident['id']}",
            headers=agent.h,
            json={"outcome": "NO_FAULT"},
        )
        assert r.status_code == 409

        # An agent scoped to another city sees neither the ticket nor the incident.
        away = await _staff(env, c, "SUPPORT_AGENT", other_city)
        assert (await away.get(f"/support/tickets/{ticket['id']}")).status_code == 404
        queue = (await away.get("/support/tickets")).json()["items"]
        assert ticket["id"] not in {t["id"] for t in queue}

        # Too late after 72 h.
        await env.auth.db.execute(
            "UPDATE trips SET delivered_at = delivered_at - interval '73 hours' WHERE id = $1",
            uuid.UUID(trip_id),
        )
        r = await c.post(
            f"/v1/trips/{trip_id}/incidents",
            headers=d.auth,
            json={"incident_type": "OTHER", "description": "Customer was rude to me"},
        )
        assert r.status_code == 409
        assert r.json()["code"] == "INCIDENT_WINDOW_CLOSED"
        assert driver_id


async def test_driver_sos_and_cash_mismatch_ticket(env: Env) -> None:
    async with env.auth.client() as c:
        d, _, customer, trip_id = await _assigned(env.auth, c)
        body = {"location": {"lat": 9.0112, "lng": 38.7613, "accuracy_m": 12}, "note": "Accident"}
        r = await c.post("/v1/driver/sos", headers=d.auth, json=body)
        assert r.status_code == 400  # Idempotency-Key required
        key = _key()
        r = await c.post("/v1/driver/sos", headers=d.auth | key, json=body)
        assert r.status_code == 201, r.text
        sos = r.json()
        assert (sos["ticket_type"], sos["priority"], sos["trip_id"]) == ("SOS", "URGENT", trip_id)
        assert "9.011200, 38.761300" in sos["messages"][0]["body"]
        again = await c.post("/v1/driver/sos", headers=d.auth | key, json=body)
        assert again.json()["id"] == sos["id"]
        alert = await env.auth.db.fetchval(
            "SELECT payload->>'lat' FROM outbox_events"
            " WHERE aggregate_id = $1 AND event_type = 'support.sos'",
            uuid.UUID(sos["id"]),
        )
        assert float(alert) == 9.0112

        code = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()["delivery_code"]
        await _to_dropoff(d, trip_id)
        r = await _event(
            d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=code, receiver_name="Mulu",
            photo_file_ids=[await d.upload("DELIVERY_PHOTO")],
        )  # fmt: skip
        total = r.json()["cash_to_collect"]["amount"]
        r = await c.post(
            f"/v1/driver/trips/{trip_id}/cash-confirmation",
            headers=d.auth | _key(),
            json={"amount": {"amount": total - 2000}, "note": "Customer short by 20 birr"},
        )
        assert r.status_code == 202
        tickets = (await c.get("/v1/support/tickets", headers=d.auth)).json()["items"]
        assert [t["ticket_type"] for t in tickets] == ["PAYMENT", "SOS"]

        agent = await _staff(env, c, "SUPPORT_AGENT")
        urgent = (await agent.get("/support/tickets", priority="URGENT")).json()["items"]
        assert sos["id"] in {t["id"] for t in urgent}
        other, _ = await _driver(env.auth, c, 2.0)
        assert (
            await c.get(f"/v1/support/tickets/{sos['id']}", headers=other.auth)
        ).status_code == 404


async def test_rating_moderation(env: Env) -> None:
    async with env.auth.client() as c:
        _, driver_id, customer, trip_id, _ = await _completed(env.auth, c)
        await c.post(
            f"/v1/trips/{trip_id}/rating", headers=customer, json={"stars": 1, "comment": "abuse"}
        )
        rating_id = await env.auth.db.fetchval(
            "SELECT id FROM ratings WHERE trip_id = $1", uuid.UUID(trip_id)
        )
        analyst = await _staff(env, c, "ANALYST")
        r = await c.patch(
            f"/v1/admin/ratings/{rating_id}",
            headers=analyst.h,
            json={"is_hidden": True, "reason": "abusive"},
        )
        assert r.status_code == 403
        agent = await _staff(env, c, "SUPPORT_AGENT")
        r = await c.patch(
            f"/v1/admin/ratings/{rating_id}",
            headers=agent.h,
            json={"is_hidden": True, "reason": "Abusive"},
        )
        assert r.status_code == 200, r.text
    row = await env.auth.db.fetchrow(
        "SELECT rating_avg, rating_count FROM drivers WHERE user_id = $1", uuid.UUID(driver_id)
    )
    assert (row["rating_avg"], row["rating_count"]) == (None, 0)
