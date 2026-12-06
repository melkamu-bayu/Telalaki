"""Payments and the ledger (M6.1): cash confirmation completes the trip with the D-07
postings, the ledger stays balanced (in the service and in the database), and a driver
whose wallet reaches the blocking limit cannot go online (FR-DRV-05/15/18, DOC-16 §11)."""

import uuid
from collections.abc import AsyncIterator

import asyncpg
import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.modules.ledger.api import Account, driver_wallet, post, reconcile
from tests.integration.auth_helpers import AuthEnv
from tests.integration.test_dispatch import _driver
from tests.integration.test_trip_progress import AT_DROPOFF, _assigned, _event, _to_dropoff
from tests.integration.test_trip_progress import env as env
from tests.integration.test_trips import _booking, _key, _quote

pytestmark = pytest.mark.integration


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as s:
            yield s
    finally:
        await engine.dispose()


async def test_cash_confirmation_completes_the_trip_and_posts_the_ledger(env: AuthEnv) -> None:
    async with env.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env, c)
        r = await d.send("POST", f"/trips/{trip_id}/cash-confirmation", {"amount": {"amount": 100}})
        assert r.status_code == 400  # Idempotency-Key required
        r = await c.post(
            f"/v1/driver/trips/{trip_id}/cash-confirmation",
            headers=d.auth | _key(),
            json={"amount": {"amount": 100}},
        )
        assert r.status_code == 409  # not delivered yet
        assert r.json()["code"] == "INVALID_STATE_TRANSITION"

        code = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()["delivery_code"]
        await _to_dropoff(d, trip_id)
        r = await _event(
            d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=code, receiver_name="Mulu",
            photo_file_ids=[await d.upload("DELIVERY_PHOTO")],
        )  # fmt: skip
        total = r.json()["cash_to_collect"]["amount"]
        earning = r.json()["driver_earning"]["amount"]

        async def confirm(
            amount: int, key: dict[str, str], note: str | None = None
        ) -> httpx.Response:
            body: dict[str, object] = {"amount": {"amount": amount, "currency": "ETB"}}
            if note:
                body["note"] = note
            return await c.post(
                f"/v1/driver/trips/{trip_id}/cash-confirmation", headers=d.auth | key, json=body
            )

        r = await confirm(total - 5_000, _key())
        assert r.status_code == 422  # a different amount needs a note
        r = await confirm(total - 5_000, _key(), "Customer paid 50 ETB less")
        assert r.status_code == 202, r.text
        assert r.json() == {
            "status": "UNDER_REVIEW",
            "expected": {"amount": total, "currency": "ETB"},
            "reported": {"amount": total - 5_000, "currency": "ETB"},
        }
        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert trip["status"] == "DELIVERED"
        assert trip["payment"]["status"] == "PENDING"

        key = _key()
        r = await confirm(total, key)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "COMPLETED"
        assert r.json()["cash_to_collect"] is None
        again = await confirm(total, key)
        assert again.status_code == 200
        assert again.json() == r.json()
        r = await confirm(total, _key())
        assert r.status_code == 409  # confirmed once

        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert trip["status"] == "COMPLETED"
        assert trip["payment"]["status"] == "PAID"
        assert trip["payment"]["final_total"] == {"amount": total, "currency": "ETB"}
        assert trip["status_timeline"][-1]["status"] == "COMPLETED"

        # The driver kept the cash, so they owe Telalaki T - E.
        wallet = (await d.get("/wallet")).json()
        assert wallet["balance"] == {"amount": -(total - earning), "currency": "ETB"}
        assert wallet["blocking_limit"]["amount"] == -200_000
        assert wallet["state"] == "OK"
        entries = (await d.get("/wallet/entries")).json()
        assert [(e["type"], e["amount"]["amount"], e["trip_id"]) for e in entries["items"]] == [
            ("TRIP_CASH_SETTLEMENT", -(total - earning), trip_id)
        ]
        assert entries["next_cursor"] is None

        # Paid: the customer can book again.
        quote_id = await _quote(c, customer)
        r = await c.post("/v1/trips", headers=customer | _key(), json=_booking(quote_id))
        assert r.status_code == 201, r.text

    tid = uuid.UUID(trip_id)
    pay = await env.db.fetchrow(
        "SELECT method, status, amount_santim FROM payments WHERE trip_id = $1", tid
    )
    assert dict(pay) == {"method": "CASH", "status": "SUCCEEDED", "amount_santim": total}
    lines = await env.db.fetch(
        "SELECT a.account_type, e.amount_santim FROM ledger_entries e"
        " JOIN ledger_transactions t ON t.id = e.transaction_id"
        " JOIN ledger_accounts a ON a.id = e.account_id WHERE t.trip_id = $1",
        tid,
    )
    posted = {r["account_type"]: r["amount_santim"] for r in lines}
    assert posted["DRIVER_WALLET"] == total - earning
    assert sum(posted.values()) == 0
    assert posted["PLATFORM_REVENUE"] < 0
    figures = await env.db.fetchrow(
        "SELECT final_total_santim, driver_earning_santim, commission_santim, completed_at"
        " FROM trips WHERE id = $1",
        tid,
    )
    assert figures["final_total_santim"] == total
    assert figures["driver_earning_santim"] == earning
    assert figures["completed_at"] is not None
    mismatch = await env.db.fetchval(
        "SELECT payload->>'reported_santim' FROM outbox_events"
        " WHERE aggregate_id = $1 AND event_type = 'trip.cash_mismatch'",
        tid,
    )
    assert int(mismatch) == total - 5_000
    assert driver_id


async def test_wallet_at_the_blocking_limit_keeps_the_driver_offline(
    env: AuthEnv, session: AsyncSession
) -> None:
    async with env.client() as c:
        d, driver_id = await _driver(env, c, 1.0)
        owner = uuid.UUID(driver_id)
        await post(
            session,
            tx_type="MANUAL_ADJUSTMENT",
            description="Test: driver owes 1,999 ETB",
            lines=[(driver_wallet(owner), 199_900), (Account("ADJUSTMENT"), -199_900)],
            idempotency_key=f"test-owes:{owner}",
        )
        await session.commit()
        assert (await d.get("/wallet")).json()["state"] == "WARNING"
        assert (await d.send("POST", "/availability", {"online": True})).status_code == 200

        await post(
            session,
            tx_type="MANUAL_ADJUSTMENT",
            description="Test: one more birr",
            lines=[(driver_wallet(owner), 100), (Account("ADJUSTMENT"), -100)],
            idempotency_key=f"test-owes-more:{owner}",
        )
        await session.commit()
        wallet = (await d.get("/wallet")).json()
        assert wallet["balance"]["amount"] == -200_000
        assert wallet["state"] == "BLOCKED"
        r = await d.send("POST", "/availability", {"online": True})
        assert r.status_code == 403
        assert {e["code"] for e in r.json()["errors"]} == {"WALLET_BLOCKED"}

        # Posting the same business event again records it once.
        again = await post(
            session,
            tx_type="MANUAL_ADJUSTMENT",
            description="Test: one more birr",
            lines=[(driver_wallet(owner), 100), (Account("ADJUSTMENT"), -100)],
            idempotency_key=f"test-owes-more:{owner}",
        )
        await session.commit()
        assert again.replayed
        assert (await d.get("/wallet")).json()["balance"]["amount"] == -200_000
        assert (await reconcile(session)).ok


async def _write_transaction(
    conn: asyncpg.Connection, account: uuid.UUID, lines: list[int]
) -> None:
    tx = uuid.uuid4()
    async with conn.transaction():
        await conn.execute(
            "INSERT INTO ledger_transactions (id, tx_type, description, idempotency_key)"
            " VALUES ($1, 'MANUAL_ADJUSTMENT', 'test', $2)",
            tx,
            f"test-unbalanced:{tx}",
        )
        for amount in lines:
            await conn.execute(
                "INSERT INTO ledger_entries (id, transaction_id, account_id, amount_santim)"
                " VALUES ($1, $2, $3, $4)",
                uuid.uuid4(),
                tx,
                account,
                amount,
            )


async def test_database_refuses_an_unbalanced_transaction(env: AuthEnv) -> None:
    """The deferred trigger is the last line of defence behind the service's own check."""
    url = get_settings().database_url.get_secret_value().replace("+asyncpg", "")
    conn = await asyncpg.connect(url)  # the application role
    try:
        account = await conn.fetchval(
            "INSERT INTO ledger_accounts (id, account_type) VALUES ($1, 'ADJUSTMENT')"
            " ON CONFLICT DO NOTHING RETURNING id",
            uuid.uuid4(),
        ) or await conn.fetchval(
            "SELECT id FROM ledger_accounts WHERE account_type = 'ADJUSTMENT'"
            " AND owner_user_id IS NULL"
        )
        for lines in ([500], [500, -400], []):
            with pytest.raises(asyncpg.CheckViolationError, match="unbalanced"):
                await _write_transaction(conn, account, lines)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("UPDATE ledger_entries SET amount_santim = 1")
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("DELETE FROM ledger_transactions")
    finally:
        await conn.close()
