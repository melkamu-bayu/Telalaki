"""Admin authentication and RBAC end to end against PostgreSQL and Redis (M2.3).

Covers FR-AUTH-06/07, FR-ADM-CFG-01, DOC-18 §3-4 and TC-ADM-001…005.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
import pytest

from telalaki.modules.admin.deps import admin_service
from telalaki.modules.admin.rbac import ROLES
from telalaki.modules.admin.schemas import RoleGrantIn
from tests.integration.admin_helpers import PASSWORD, AdminEnv, make_admin_env

pytestmark = pytest.mark.integration
ADDIS_ABABA = uuid.UUID("01a24767-e9ef-72dd-8284-95d23f8c37f2")


@pytest.fixture
async def env() -> AsyncIterator[AdminEnv]:
    async for e in make_admin_env():
        yield e


@dataclass
class Enrolled:
    id: str
    email: str
    secret: str
    recovery_codes: list[str]


async def _invite(env: AdminEnv, role: str, city: uuid.UUID | None = None) -> tuple[str, str]:
    """Create an invited admin directly (as the bootstrap command does); returns email, token."""

    class _Req:
        app = env.app

    service = admin_service(_Req(), env.app.state.redis)  # type: ignore[arg-type]
    email = env.new_email()
    async with env.app.state.session_factory() as session:
        _, token = await service.invite(
            session,
            None,
            email=email,
            full_name="Test Admin",
            phone_e164=None,
            grants=[RoleGrantIn(role=role, city_id=city)],
            ip=None,
            send_email=False,
        )
    return email, token


async def _enrol(
    env: AdminEnv, c: httpx.AsyncClient, role: str = "SUPER_ADMIN", city: uuid.UUID | None = None
) -> Enrolled:
    email, token = await _invite(env, role, city)
    r = await c.post(
        "/v1/admin/auth/mfa/setup/start", json={"invite_token": token, "password": PASSWORD}
    )
    assert r.status_code == 200, r.text
    secret = r.json()["secret"]
    assert r.json()["otpauth_uri"].startswith("otpauth://totp/")
    admin_id = str(await env.db.fetchval("SELECT id FROM admin_users WHERE email = $1", email))
    r = await c.post(
        "/v1/admin/auth/mfa/setup",
        json={"invite_token": token, "code": await env.fresh_code(admin_id, secret)},
    )
    assert r.status_code == 200, r.text
    return Enrolled(admin_id, email, secret, r.json()["recovery_codes"])


async def _login(
    env: AdminEnv, c: httpx.AsyncClient, admin: Enrolled, password: str = PASSWORD
) -> str:
    r = await c.post("/v1/admin/auth/login", json={"email": admin.email, "password": password})
    assert r.status_code == 200, r.text
    mfa = r.json()["mfa_token"]
    r = await c.post(
        "/v1/admin/auth/mfa/verify",
        headers={"Authorization": f"Bearer {mfa}"},
        json={"code": await env.fresh_code(admin.id, admin.secret)},
    )
    assert r.status_code == 200, r.text
    return r.json()["session_token"]  # type: ignore[no-any-return]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _step_up(env: AdminEnv, c: httpx.AsyncClient, admin: Enrolled, token: str) -> None:
    r = await c.post(
        "/v1/admin/auth/mfa/step-up",
        headers=_auth(token),
        json={"code": await env.fresh_code(admin.id, admin.secret)},
    )
    assert r.status_code == 204, r.text


# ------------------------------------------------------------------ enrolment and login
async def test_invite_enrol_login_and_me(env: AdminEnv) -> None:
    """TC-ADM-001, TC-ADM-003."""
    async with env.client() as c:
        admin = await _enrol(env, c, "SUPPORT_AGENT")
        assert len(admin.recovery_codes) == 10
        assert len(set(admin.recovery_codes)) == 10
        token = await _login(env, c, admin)
        me = (await c.get("/v1/admin/me", headers=_auth(token))).json()
    assert me["email"] == admin.email
    assert [r["role"] for r in me["roles"]] == ["SUPPORT_AGENT"]
    assert set(me["permissions"]) == set(ROLES["SUPPORT_AGENT"][1])
    assert me["idle_timeout_s"] == 1800
    stored = await env.db.fetchrow(
        "SELECT password_hash, mfa_secret_enc FROM admin_users WHERE id = $1", uuid.UUID(admin.id)
    )
    assert stored["password_hash"].startswith("$argon2id$v=19$m=65536,t=3,p=1$")
    assert admin.secret.encode() not in bytes(stored["mfa_secret_enc"])
    codes = await env.db.fetch(
        "SELECT code_hash FROM admin_recovery_codes WHERE admin_user_id = $1", uuid.UUID(admin.id)
    )
    assert all(
        c.replace("-", "") not in r["code_hash"] for r in codes for c in admin.recovery_codes
    )


async def test_password_policy_on_enrolment(env: AdminEnv) -> None:
    email, token = await _invite(env, "ANALYST")
    async with env.client() as c:
        for password, expected in (
            ("short-pass1", "at least 12 characters"),
            ("password1234", "breached"),
            (email.split("@")[0] + "-Secure-77", "email name"),
        ):
            r = await c.post(
                "/v1/admin/auth/mfa/setup/start", json={"invite_token": token, "password": password}
            )
            assert r.status_code == 422, password
            assert expected in r.json()["errors"][0]["message"], r.json()


async def test_invite_link_is_single_use(env: AdminEnv) -> None:
    email, token = await _invite(env, "ANALYST")
    async with env.client() as c:
        r = await c.post(
            "/v1/admin/auth/mfa/setup/start", json={"invite_token": token, "password": PASSWORD}
        )
        secret = r.json()["secret"]
        admin_id = str(await env.db.fetchval("SELECT id FROM admin_users WHERE email = $1", email))
        body = {"invite_token": token, "code": await env.fresh_code(admin_id, secret)}
        assert (await c.post("/v1/admin/auth/mfa/setup", json=body)).status_code == 200
        body["code"] = await env.fresh_code(admin_id, secret)
        r = await c.post("/v1/admin/auth/mfa/setup", json=body)
        assert r.json()["code"] == "LINK_INVALID"
        r = await c.post(
            "/v1/admin/auth/mfa/setup/start", json={"invite_token": token, "password": PASSWORD}
        )
        assert r.json()["code"] == "LINK_INVALID"


async def test_invited_admin_cannot_log_in(env: AdminEnv) -> None:
    email, _ = await _invite(env, "ANALYST")
    async with env.client() as c:
        r = await c.post("/v1/admin/auth/login", json={"email": email, "password": PASSWORD})
    assert r.json()["code"] == "INVALID_CREDENTIALS"


# ------------------------------------------------------------------ lockout and MFA
async def test_lockout_after_five_failures(env: AdminEnv) -> None:
    """TC-ADM-002: locked 15 min, audited; correct password refused while locked."""
    async with env.client() as c:
        admin = await _enrol(env, c, "ANALYST")
        for _ in range(5):
            r = await c.post(
                "/v1/admin/auth/login", json={"email": admin.email, "password": "wrong-password-1"}
            )
            assert r.json()["code"] == "INVALID_CREDENTIALS"
        r = await c.post("/v1/admin/auth/login", json={"email": admin.email, "password": PASSWORD})
        assert r.status_code == 429
        assert 0 < int(r.headers["retry-after"]) <= 900
    row = await env.db.fetchrow(
        "SELECT locked_until > now() AS locked, failed_login_count FROM admin_users WHERE id = $1",
        uuid.UUID(admin.id),
    )
    assert row["locked"]
    assert row["failed_login_count"] == 5
    actions = [
        r["action"]
        for r in await env.db.fetch(
            "SELECT action FROM audit_logs WHERE entity_id = $1 ORDER BY id", admin.id
        )
    ]
    assert actions.count("admin.login_failed") == 5
    assert "admin.locked" in actions


async def test_unknown_email_behaves_like_known(env: AdminEnv) -> None:
    unknown = f"nobody-{uuid.uuid4().hex[:8]}@example.test"
    async with env.client() as c:
        codes = [
            (
                await c.post("/v1/admin/auth/login", json={"email": unknown, "password": "x" * 12})
            ).status_code
            for _ in range(6)
        ]
    assert codes == [401] * 5 + [429]


async def test_pre_mfa_token_is_limited(env: AdminEnv) -> None:
    async with env.client() as c:
        admin = await _enrol(env, c, "ANALYST")
        r = await c.post("/v1/admin/auth/login", json={"email": admin.email, "password": PASSWORD})
        mfa = r.json()["mfa_token"]
        assert r.json()["expires_in"] == 300
        assert (await c.get("/v1/admin/me", headers=_auth(mfa))).status_code == 401
        for _ in range(5):
            r = await c.post(
                "/v1/admin/auth/mfa/verify", headers=_auth(mfa), json={"code": "000000"}
            )
            assert r.json()["code"] in ("MFA_INVALID", "UNAUTHENTICATED")
        r = await c.post(
            "/v1/admin/auth/mfa/verify",
            headers=_auth(mfa),
            json={"code": await env.fresh_code(admin.id, admin.secret)},
        )
        assert r.status_code == 401


async def test_totp_code_cannot_be_replayed(env: AdminEnv) -> None:
    async with env.client() as c:
        admin = await _enrol(env, c, "ANALYST")
        code = await env.fresh_code(admin.id, admin.secret)
        tokens = []
        for _ in range(2):
            r = await c.post(
                "/v1/admin/auth/login", json={"email": admin.email, "password": PASSWORD}
            )
            tokens.append(r.json()["mfa_token"])
        first = await c.post(
            "/v1/admin/auth/mfa/verify", headers=_auth(tokens[0]), json={"code": code}
        )
        second = await c.post(
            "/v1/admin/auth/mfa/verify", headers=_auth(tokens[1]), json={"code": code}
        )
    assert first.status_code == 200
    assert second.json()["code"] == "MFA_INVALID"


async def test_recovery_code_works_once(env: AdminEnv) -> None:
    async with env.client() as c:
        admin = await _enrol(env, c, "ANALYST")
        code = admin.recovery_codes[0].lower()  # case and separator do not matter
        results = []
        for _ in range(2):
            r = await c.post(
                "/v1/admin/auth/login", json={"email": admin.email, "password": PASSWORD}
            )
            r = await c.post(
                "/v1/admin/auth/mfa/verify",
                headers=_auth(r.json()["mfa_token"]),
                json={"recovery_code": code},
            )
            results.append(r.status_code)
    assert results == [200, 401]


# ------------------------------------------------------------------ session lifetime
async def test_idle_and_absolute_timeouts_and_logout(env: AdminEnv) -> None:
    """TC-ADM-004 (server side)."""
    async with env.client() as c:
        admin = await _enrol(env, c, "ANALYST")
        idle = await _login(env, c, admin)
        await env.db.execute(
            "UPDATE admin_sessions SET last_activity_at = now() - interval '31 minutes' "
            "WHERE admin_user_id = $1 AND mfa_verified AND revoked_at IS NULL",
            uuid.UUID(admin.id),
        )
        assert (await c.get("/v1/admin/me", headers=_auth(idle))).status_code == 401

        absolute = await _login(env, c, admin)
        await env.db.execute(
            "UPDATE admin_sessions SET expires_at = now() - interval '1 second' "
            "WHERE admin_user_id = $1 AND revoked_at IS NULL",
            uuid.UUID(admin.id),
        )
        assert (await c.get("/v1/admin/me", headers=_auth(absolute))).status_code == 401

        token = await _login(env, c, admin)
        assert (await c.get("/v1/admin/me", headers=_auth(token))).status_code == 200
        assert (await c.post("/v1/admin/auth/logout", headers=_auth(token))).status_code == 204
        assert (await c.get("/v1/admin/me", headers=_auth(token))).status_code == 401


# ------------------------------------------------------------------ RBAC
async def test_permission_denied_is_audited(env: AdminEnv) -> None:
    """TC-ADM-005 (API side)."""
    async with env.client() as c:
        agent = await _enrol(env, c, "SUPPORT_AGENT")
        token = await _login(env, c, agent)
        r = await c.get("/v1/admin/roles", headers=_auth(token))
        assert (r.status_code, r.json()["code"]) == (403, "FORBIDDEN")
        r = await c.get("/v1/admin/admin-users", headers=_auth(token))
        assert r.status_code == 403
    denied = await env.db.fetch(
        "SELECT entity_id FROM audit_logs "
        "WHERE action = 'admin.permission_denied' AND actor_id = $1",
        uuid.UUID(agent.id),
    )
    assert [d["entity_id"] for d in denied] == ["admins.manage", "admins.manage"]


async def test_seeded_roles_match_catalog(env: AdminEnv) -> None:
    async with env.client() as c:
        admin = await _enrol(env, c)
        roles = (await c.get("/v1/admin/roles", headers=_auth(await _login(env, c, admin)))).json()
    assert {r["code"]: set(r["permissions"]) for r in roles} == {
        code: set(perms) for code, (_, perms) in ROLES.items()
    }
    assert all(r["is_system"] for r in roles)


async def test_city_scoped_role(env: AdminEnv) -> None:
    async with env.client() as c:
        dispatcher = await _enrol(env, c, "DISPATCHER", city=ADDIS_ABABA)
        me = (await c.get("/v1/admin/me", headers=_auth(await _login(env, c, dispatcher)))).json()
    assert me["roles"] == [
        {"role": "DISPATCHER", "name": "Dispatcher", "city_id": str(ADDIS_ABABA)}
    ]


# ------------------------------------------------------------------ admin management
async def test_inviting_requires_step_up_and_sends_email(env: AdminEnv) -> None:
    async with env.client() as c:
        boss = await _enrol(env, c)
        token = await _login(env, c, boss)
        new_email = env.new_email()
        body = {"email": new_email, "full_name": "New Analyst", "roles": [{"role": "ANALYST"}]}
        r = await c.post("/v1/admin/admin-users", headers=_auth(token), json=body)
        assert r.json()["code"] == "REAUTH_REQUIRED"
        await _step_up(env, c, boss, token)
        r = await c.post("/v1/admin/admin-users", headers=_auth(token), json=body)
        assert r.status_code == 201, r.text
        assert r.json()["status"] == "INVITED"
        assert env.email.link_token(new_email)
        assert "#token=" in env.email.messages[-1][2]
        r = await c.post("/v1/admin/admin-users", headers=_auth(token), json=body)
        assert r.json()["code"] == "EMAIL_IN_USE"
        bad = {
            **body,
            "email": env.new_email(),
            "roles": [{"role": "SUPER_ADMIN", "city_id": str(ADDIS_ABABA)}],
        }
        r = await c.post("/v1/admin/admin-users", headers=_auth(token), json=bad)
        assert r.json()["errors"][0]["code"] == "super_admin_city"


async def test_deactivation_revokes_sessions_and_self_change_is_refused(env: AdminEnv) -> None:
    async with env.client() as c:
        boss = await _enrol(env, c)
        analyst = await _enrol(env, c, "ANALYST")
        boss_token = await _login(env, c, boss)
        analyst_token = await _login(env, c, analyst)
        await _step_up(env, c, boss, boss_token)
        r = await c.patch(
            f"/v1/admin/admin-users/{boss.id}",
            headers=_auth(boss_token),
            json={"status": "DEACTIVATED"},
        )
        assert r.json()["code"] == "SELF_CHANGE_NOT_ALLOWED"
        r = await c.patch(
            f"/v1/admin/admin-users/{analyst.id}",
            headers=_auth(boss_token),
            json={"status": "DEACTIVATED"},
        )
        assert r.status_code == 200, r.text
        assert (await c.get("/v1/admin/me", headers=_auth(analyst_token))).status_code == 401
        r = await c.post(
            "/v1/admin/auth/login", json={"email": analyst.email, "password": PASSWORD}
        )
        assert r.json()["code"] == "INVALID_CREDENTIALS"
    audit = await env.db.fetchrow(
        "SELECT before_state, after_state FROM audit_logs WHERE action = 'admin.updated' "
        "AND entity_id = $1",
        analyst.id,
    )
    assert '"DEACTIVATED"' in audit["after_state"]


async def test_role_change_takes_effect(env: AdminEnv) -> None:
    async with env.client() as c:
        boss = await _enrol(env, c)
        analyst = await _enrol(env, c, "ANALYST")
        boss_token = await _login(env, c, boss)
        await _step_up(env, c, boss, boss_token)
        r = await c.patch(
            f"/v1/admin/admin-users/{analyst.id}",
            headers=_auth(boss_token),
            json={"roles": [{"role": "FINANCE_OFFICER"}]},
        )
        assert [g["role"] for g in r.json()["roles"]] == ["FINANCE_OFFICER"]
        me = (await c.get("/v1/admin/me", headers=_auth(await _login(env, c, analyst)))).json()
    assert "finance.payouts" in me["permissions"]


# ------------------------------------------------------------------ recovery
async def test_password_reset_flow(env: AdminEnv) -> None:
    async with env.client() as c:
        admin = await _enrol(env, c, "ANALYST")
        old_session = await _login(env, c, admin)
        r = await c.post("/v1/admin/auth/password/forgot", json={"email": admin.email.upper()})
        assert r.status_code == 202
        token = env.email.link_token(admin.email)
        r = await c.post(
            "/v1/admin/auth/password/reset", json={"token": token, "password": "short"}
        )
        assert r.status_code == 422
        new_password = "Another-Strong-Pass-42"  # noqa: S105 - test fixture
        r = await c.post(
            "/v1/admin/auth/password/reset", json={"token": token, "password": new_password}
        )
        assert r.status_code == 204
        assert (await c.get("/v1/admin/me", headers=_auth(old_session))).status_code == 401
        r = await c.post(
            "/v1/admin/auth/password/reset", json={"token": token, "password": new_password}
        )
        assert r.json()["code"] == "LINK_INVALID"
        r = await c.post("/v1/admin/auth/login", json={"email": admin.email, "password": PASSWORD})
        assert r.json()["code"] == "INVALID_CREDENTIALS"
        assert await _login(env, c, admin, new_password)


async def test_forgot_password_for_unknown_email_looks_the_same(env: AdminEnv) -> None:
    async with env.client() as c:
        r = await c.post(
            "/v1/admin/auth/password/forgot",
            json={"email": f"ghost-{uuid.uuid4().hex[:8]}@example.test"},
        )
    assert r.status_code == 202
    assert env.email.messages == []


async def test_mfa_reset_by_super_admin(env: AdminEnv) -> None:
    """FR-AUTH-07: Super Admin only, with reason and audit; the admin re-enrols."""
    async with env.client() as c:
        boss = await _enrol(env, c)
        target = await _enrol(env, c, "ANALYST")
        boss_token = await _login(env, c, boss)
        target_token = await _login(env, c, target)
        await _step_up(env, c, boss, boss_token)
        r = await c.post(
            f"/v1/admin/admin-users/{boss.id}/mfa-reset",
            headers=_auth(boss_token),
            json={"reason": "lost phone"},
        )
        assert r.json()["code"] == "SELF_CHANGE_NOT_ALLOWED"
        r = await c.post(
            f"/v1/admin/admin-users/{target.id}/mfa-reset",
            headers=_auth(boss_token),
            json={"reason": "lost phone"},
        )
        assert r.status_code == 202, r.text
        assert (await c.get("/v1/admin/me", headers=_auth(target_token))).status_code == 401
        r = await c.post("/v1/admin/auth/login", json={"email": target.email, "password": PASSWORD})
        assert r.json()["code"] == "INVALID_CREDENTIALS"
        invite = env.email.link_token(target.email)
        r = await c.post(
            "/v1/admin/auth/mfa/setup/start", json={"invite_token": invite, "password": PASSWORD}
        )
        assert r.status_code == 200
    row = await env.db.fetchrow(
        "SELECT reason, actor_id FROM audit_logs "
        "WHERE action = 'admin.mfa_reset' AND entity_id = $1",
        target.id,
    )
    assert row["reason"] == "lost phone"
    assert str(row["actor_id"]) == boss.id


async def test_non_super_admin_cannot_manage_admins(env: AdminEnv) -> None:
    async with env.client() as c:
        manager = await _enrol(env, c, "OPERATIONS_MANAGER")
        token = await _login(env, c, manager)
        r = await c.post(
            f"/v1/admin/admin-users/{uuid.uuid4()}/mfa-reset",
            headers=_auth(token),
            json={"reason": "attempt"},
        )
    assert r.status_code == 403


async def test_bootstrap_refuses_when_super_admin_exists(env: AdminEnv) -> None:
    from telalaki.entrypoints.admin_bootstrap import bootstrap

    async with env.client() as c:
        await _enrol(env, c)
    with pytest.raises(SystemExit, match="already exists"):
        await bootstrap("second@example.test", "Second Admin")
