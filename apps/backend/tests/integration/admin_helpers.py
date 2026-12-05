"""Shared setup for admin auth integration tests: real PostgreSQL and Redis, a test-only
email sender that captures links, and cleanup of the admins a test creates."""

import base64
import os
import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import asyncpg
import httpx
import pyotp
from fastapi import FastAPI

from telalaki.core.app_factory import build_app
from telalaki.core.config import Settings
from telalaki.core.security.breached_passwords import Sha1SetChecker
from telalaki.core.security.field_encryption import LocalAesGcmEncryptor
from telalaki.entrypoints.api import mount_admin
from telalaki.integrations.email import EmailDeliveryError
from telalaki.modules.admin.deps import AdminStatic
from tests.integration.auth_helpers import random_ip

PASSWORD = "Correct-Horse-Battery-9"  # noqa: S105 - test fixture


@dataclass
class CapturingEmail:
    """TEST ONLY. Records messages instead of sending them."""

    messages: list[tuple[str, str, str]] = field(default_factory=list)
    fail: bool = False

    async def send(self, to: str, subject: str, text: str) -> str:
        if self.fail:
            raise EmailDeliveryError("simulated failure")
        self.messages.append((to, subject, text))
        return f"test-{uuid.uuid4()}"

    def link_token(self, to: str) -> str:
        for recipient, _, text in reversed(self.messages):
            if recipient == to:
                match = re.search(r"#token=([A-Za-z0-9_-]+)", text)
                assert match, text
                return match.group(1)
        raise AssertionError(f"no email to {to}")


@dataclass
class AdminEnv:
    app: FastAPI
    email: CapturingEmail
    db: asyncpg.Connection
    emails: list[str]
    ip: str = field(default_factory=random_ip)

    def client(self, ip: str | None = None) -> httpx.AsyncClient:
        transport = httpx.ASGITransport(app=self.app, client=(ip or self.ip, 50000))
        return httpx.AsyncClient(transport=transport, base_url="http://test")

    def new_email(self) -> str:
        address = f"it-{uuid.uuid4().hex[:12]}@example.test"
        self.emails.append(address)
        return address

    async def fresh_code(self, admin_id: str, secret: str) -> str:
        """A current TOTP code whose time steps are not yet marked as used."""
        redis = self.app.state.redis
        keys = await redis.keys(f"admin:totp:used:{admin_id}:*")
        if keys:
            await redis.delete(*keys)
        return pyotp.TOTP(secret).now()


def _dsn(env: str) -> str:
    return os.environ[env].replace("postgresql+asyncpg://", "postgresql://", 1)


async def make_admin_env() -> AsyncIterator[AdminEnv]:
    settings = Settings()  # type: ignore[call-arg]
    app = build_app("admin-it", settings=settings)
    email = CapturingEmail()
    app.state.admin_static = AdminStatic(
        encryptor=LocalAesGcmEncryptor(os.urandom(32)),
        email=email,
        breached=Sha1SetChecker.local_stand_in(),
        recovery_pepper=os.urandom(32),
        admin_web_base_url="https://admin.test",
    )
    mount_admin(app)
    db = await asyncpg.connect(_dsn("DATABASE_URL"))
    env = AdminEnv(app, email, db, [])
    try:
        async with app.router.lifespan_context(app):
            yield env
    finally:
        await cleanup(db, env.emails)
        await db.close()


async def cleanup(db: asyncpg.Connection, emails: list[str]) -> None:
    """Remove the test admins (their audit rows stay: append-only by design)."""
    if not emails:
        return
    ids = [
        r["id"] for r in await db.fetch("SELECT id FROM admin_users WHERE email = ANY($1)", emails)
    ]
    async with db.transaction():
        await db.execute(
            "UPDATE admin_user_roles SET granted_by = NULL WHERE granted_by = ANY($1)", ids
        )
        await db.execute(
            "UPDATE admin_auth_tokens SET created_by = NULL WHERE created_by = ANY($1)", ids
        )
        for table in (
            "admin_sessions",
            "admin_auth_tokens",
            "admin_recovery_codes",
            "admin_user_roles",
        ):
            await db.execute(f"DELETE FROM {table} WHERE admin_user_id = ANY($1)", ids)  # noqa: S608
        await db.execute("DELETE FROM admin_users WHERE id = ANY($1)", ids)


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()
