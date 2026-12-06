"""Shared setup for M2 auth integration tests: real PostgreSQL and Redis, a test-only
SMS sender that captures codes, and cleanup of the users a test creates."""

import base64
import json
import os
import random
import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import asyncpg
import httpx
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI

from telalaki.core.app_factory import build_app
from telalaki.core.config import Settings
from telalaki.core.rate_limit import limit_key
from telalaki.core.security.jwt import AccessTokenService
from telalaki.core.security.otp import OtpHasher
from telalaki.entrypoints.api import mount_v1
from telalaki.integrations.sms import SmsDeliveryError
from telalaki.modules.identity.deps import IdentityStatic
from telalaki.modules.identity.service import OTP_PHONE_15M, OTP_PHONE_RESEND


@dataclass
class CapturingSms:
    """TEST ONLY. Records messages instead of sending them."""

    messages: list[tuple[str, str]] = field(default_factory=list)
    fail: bool = False

    async def send(self, phone_e164: str, text: str) -> str:
        if self.fail:
            raise SmsDeliveryError("simulated provider failure")
        self.messages.append((phone_e164, text))
        return f"test-{uuid.uuid4()}"

    def last_code(self, phone: str) -> str:
        for to, text in reversed(self.messages):
            if to == phone:
                match = re.search(r"\b(\d{6})\b", text)
                assert match, text
                return match.group(1)
        raise AssertionError(f"no SMS sent to {phone}")


def make_signing_keys() -> str:
    d = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    raw = base64.urlsafe_b64encode(d.to_bytes(32, "big")).rstrip(b"=").decode()
    return json.dumps({"current": "it-1", "keys": {"it-1": raw}})


def random_phone() -> str:
    return f"+2519{random.randint(10_000_000, 99_999_999)}"  # noqa: S311 - test data


def random_ip() -> str:
    return f"10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"  # noqa: S311


@dataclass
class AuthEnv:
    app: FastAPI
    sms: CapturingSms
    tokens: AccessTokenService
    db: asyncpg.Connection
    phones: list[str]

    def client(self, ip: str | None = None) -> httpx.AsyncClient:
        transport = httpx.ASGITransport(app=self.app, client=(ip or random_ip(), 50000))
        return httpx.AsyncClient(transport=transport, base_url="http://test")

    async def reset_resend_window(self, phone: str) -> None:
        """Skip the 60 s resend wait for ``phone`` only."""
        await self.app.state.redis.delete(limit_key(OTP_PHONE_RESEND, phone))

    async def reset_phone_limits(self, phone: str) -> None:
        """Skip the 60 s and 15 min code limits for ``phone`` only."""
        await self.app.state.redis.delete(
            limit_key(OTP_PHONE_RESEND, phone), limit_key(OTP_PHONE_15M, phone)
        )

    def phone(self) -> str:
        p = random_phone()
        self.phones.append(p)
        return p


def _dsn(env: str) -> str:
    return os.environ[env].replace("postgresql+asyncpg://", "postgresql://", 1)


async def remove_ledger_rows(trips: list[uuid.UUID], owners: list[uuid.UUID]) -> None:
    """Test clean-up only. The ledger is append-only for the app role, so the migrator
    removes the test's transactions; cached balances are corrected so reconciliation of
    what remains stays exact."""
    db = await asyncpg.connect(_dsn("MIGRATOR_DATABASE_URL"))
    try:
        async with db.transaction():
            await db.execute(
                "DELETE FROM ledger_adjustments WHERE owner_user_id = ANY($1) OR trip_id = ANY($2)",
                owners,
                trips,
            )
            txs = [
                r["id"]
                for r in await db.fetch(
                    "SELECT DISTINCT t.id FROM ledger_transactions t"
                    " LEFT JOIN ledger_entries e ON e.transaction_id = t.id"
                    " LEFT JOIN ledger_accounts a ON a.id = e.account_id"
                    " WHERE t.trip_id = ANY($1) OR a.owner_user_id = ANY($2)"
                    " OR t.payout_id IN (SELECT id FROM payouts WHERE driver_id = ANY($2))",
                    trips,
                    owners,
                )
            ]
            await db.execute(
                "UPDATE ledger_accounts a SET balance_santim = a.balance_santim - s.total"
                " FROM (SELECT account_id, sum(amount_santim) AS total FROM ledger_entries"
                " WHERE transaction_id = ANY($1) GROUP BY account_id) s WHERE a.id = s.account_id",
                txs,
            )
            await db.execute("DELETE FROM ledger_entries WHERE transaction_id = ANY($1)", txs)
            await db.execute("DELETE FROM ledger_transactions WHERE id = ANY($1)", txs)
            await db.execute("DELETE FROM ledger_accounts WHERE owner_user_id = ANY($1)", owners)
            batches = "SELECT batch_id FROM payouts WHERE driver_id = ANY($1)"
            emptied = [r["batch_id"] for r in await db.fetch(batches, owners) if r["batch_id"]]
            await db.execute("DELETE FROM payouts WHERE driver_id = ANY($1)", owners)
            await db.execute(
                "DELETE FROM payout_batches b WHERE b.id = ANY($1)"
                " AND NOT EXISTS (SELECT 1 FROM payouts p WHERE p.batch_id = b.id)",
                emptied,
            )
            await db.execute("DELETE FROM payout_methods WHERE driver_id = ANY($1)", owners)
    finally:
        await db.close()


async def make_auth_env() -> AsyncIterator[AuthEnv]:
    settings = Settings(sms_provider="none")  # type: ignore[call-arg]
    app = build_app("auth-it", settings=settings)
    sms = CapturingSms()
    tokens = AccessTokenService(make_signing_keys())
    app.state.identity_static = IdentityStatic(OtpHasher(os.urandom(32)), tokens, sms)
    mount_v1(app)
    db = await asyncpg.connect(_dsn("DATABASE_URL"))
    env = AuthEnv(app, sms, tokens, db, [])
    try:
        async with app.router.lifespan_context(app):
            yield env
    finally:
        await cleanup(db, env.phones)
        await db.close()


async def cleanup(db: asyncpg.Connection, phones: list[str]) -> None:
    """Remove what the tests created (audit rows stay: they are append-only by design)."""
    if not phones:
        return
    ids = [
        r["id"] for r in await db.fetch("SELECT id FROM users WHERE phone_e164 = ANY($1)", phones)
    ]
    async with db.transaction():
        trips = [
            r["id"]
            for r in await db.fetch(
                "SELECT id FROM trips WHERE customer_id = ANY($1) OR driver_id = ANY($1)", ids
            )
        ]
        await db.execute("UPDATE drivers SET current_trip_id = NULL WHERE user_id = ANY($1)", ids)
        await db.execute(
            "UPDATE quotes SET used_by_trip_id = NULL WHERE used_by_trip_id = ANY($1)", trips
        )
        await remove_ledger_rows(trips, ids)
        tickets = [
            r["id"]
            for r in await db.fetch(
                "SELECT id FROM support_tickets WHERE requester_id = ANY($1) OR trip_id = ANY($2)",
                ids,
                trips,
            )
        ]
        for table in ("ticket_messages", "incidents"):
            await db.execute(f"DELETE FROM {table} WHERE ticket_id = ANY($1)", tickets)  # noqa: S608
        await db.execute("DELETE FROM support_tickets WHERE id = ANY($1)", tickets)
        await db.execute("DELETE FROM outbox_events WHERE aggregate_id = ANY($1)", tickets)
        await db.execute("DELETE FROM payments WHERE trip_id = ANY($1)", trips)
        await db.execute("DELETE FROM ratings WHERE trip_id = ANY($1)", trips)
        await db.execute("DELETE FROM notifications WHERE user_id = ANY($1)", ids)
        await db.execute(  # the receiver's SMS has no user
            "DELETE FROM notifications WHERE data->>'trip_id' = ANY($1::text[])",
            [str(t) for t in trips],
        )
        await db.execute("DELETE FROM trip_location_points WHERE trip_id = ANY($1)", trips)
        for table in ("trip_offers", "driver_assignments", "trip_status_history", "trip_proofs"):
            await db.execute(f"DELETE FROM {table} WHERE trip_id = ANY($1)", trips)  # noqa: S608
        await db.execute("DELETE FROM trips WHERE id = ANY($1)", trips)  # stops, goods: cascade
        await db.execute("DELETE FROM outbox_events WHERE aggregate_id = ANY($1)", trips)
        for table in ("trip_offers", "driver_locations"):
            await db.execute(f"DELETE FROM {table} WHERE driver_id = ANY($1)", ids)  # noqa: S608
        await db.execute("DELETE FROM idempotency_keys WHERE user_id = ANY($1)", ids)
        vehicles = "SELECT id FROM vehicles WHERE driver_id = ANY($1)"
        for table in ("vehicle_photos", "vehicle_documents"):
            await db.execute(f"DELETE FROM {table} WHERE vehicle_id IN ({vehicles})", ids)  # noqa: S608
        await db.execute("UPDATE drivers SET active_vehicle_id = NULL WHERE user_id = ANY($1)", ids)
        for table in ("vehicles", "driver_documents", "driver_status_history"):
            await db.execute(f"DELETE FROM {table} WHERE driver_id = ANY($1)", ids)  # noqa: S608
        for table, column in (
            ("sessions", "user_id"),
            ("devices", "user_id"),
            ("user_consents", "user_id"),
            ("quotes", "customer_id"),
            ("customers", "user_id"),
            ("drivers", "user_id"),
            ("files", "owner_user_id"),
        ):
            await db.execute(f"DELETE FROM {table} WHERE {column} = ANY($1)", ids)  # noqa: S608
        await db.execute("DELETE FROM outbox_events WHERE aggregate_id = ANY($1)", ids)
        await db.execute("DELETE FROM users WHERE id = ANY($1)", ids)
        await db.execute("DELETE FROM otp_challenges WHERE phone_e164 = ANY($1)", phones)
