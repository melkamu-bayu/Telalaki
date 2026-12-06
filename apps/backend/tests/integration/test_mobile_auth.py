"""Customer/driver authentication end to end against PostgreSQL and Redis (M2.2).

Covers FR-AUTH-01…05, 09, 10 and DOC-18 §3: OTP limits and expiry, token rotation and
reuse detection, immediate revocation, app separation, suspension and deletion.
"""

import datetime as dt
import uuid
from collections.abc import AsyncIterator

import httpx
import jwt as pyjwt
import pytest
from redis.asyncio import Redis

from telalaki.core.security.jwt import App
from tests.integration.auth_helpers import AuthEnv, make_auth_env, random_ip

pytestmark = pytest.mark.integration
ADDIS_ABABA = "01a24767-e9ef-72dd-8284-95d23f8c37f2"


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        yield e


def _device(install_id: str | None = None) -> dict[str, str]:
    return {
        "install_id": install_id or f"inst-{uuid.uuid4()}",
        "platform": "ANDROID",
        "model": "Pixel",
        "app_version": "1.0.0",
    }


async def _login(
    env: AuthEnv,
    c: httpx.AsyncClient,
    phone: str,
    app: str = "CUSTOMER",
    device: dict[str, str] | None = None,
    phone_input: str | None = None,
) -> dict:  # type: ignore[type-arg]
    r = await c.post("/v1/auth/otp/request", json={"phone": phone_input or phone, "app": app})
    assert r.status_code == 202, r.text
    challenge = r.json()["challenge_id"]
    r = await c.post(
        "/v1/auth/otp/verify",
        json={
            "challenge_id": challenge,
            "code": env.sms.last_code(phone),
            "device": device or _device(),
        },
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _auth(tokens: dict) -> dict[str, str]:  # type: ignore[type-arg]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


# ------------------------------------------------------------------ registration and login
async def test_customer_registration_flow(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        local_form = "0" + phone[4:]  # 09XXXXXXXX as typed in the app
        tokens = await _login(env, c, phone, phone_input=local_form)
        assert tokens["user"]["phone"] == phone
        assert tokens["profile_status"] == "PROFILE_REQUIRED"
        assert tokens["expires_in"] == 900

        r = await c.post(
            "/v1/customer/profile",
            headers=_auth(tokens),
            json={
                "full_name": "Abebe Kebede",
                "email": None,
                "language": "en",
                "accepted_terms_version": "draft-2026-12",
                "accepted_privacy_version": "draft-2026-12",
            },
        )
        assert r.status_code == 201, r.text
        assert r.json()["full_name"] == "Abebe Kebede"

        me = (await c.get("/v1/me", headers=_auth(tokens))).json()
        assert me["profile_status"] == "COMPLETE"
        assert me["user"]["language"] == "en"
        consents = await env.db.fetch(
            "SELECT document, version FROM user_consents WHERE user_id = $1 ORDER BY document",
            uuid.UUID(me["user"]["id"]),
        )
        assert [(r["document"], r["version"]) for r in consents] == [
            ("PRIVACY", "draft-2026-12"),
            ("TERMS", "draft-2026-12"),
        ]
        again = await c.post(
            "/v1/customer/profile",
            headers=_auth(tokens),
            json={
                "full_name": "Abebe Kebede",
                "accepted_terms_version": "1",
                "accepted_privacy_version": "1",
            },
        )
        assert again.json()["code"] == "PROFILE_ALREADY_EXISTS"


async def test_token_responses_are_not_cached(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
        r = await c.post(
            "/v1/auth/otp/verify",
            json={
                "challenge_id": r.json()["challenge_id"],
                "code": env.sms.last_code(phone),
                "device": _device(),
            },
        )
        assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("phone", ["0811234567", "+447911123456", "12345", "+2519123"])
async def test_non_ethiopian_mobile_numbers_rejected(env: AuthEnv, phone: str) -> None:
    async with env.client() as c:
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
    assert r.status_code == 422
    assert r.json()["errors"][0]["field"] == "phone"
    assert env.sms.messages == []


async def test_same_response_for_new_and_existing_numbers(env: AuthEnv) -> None:
    """No account enumeration: the request looks the same whether the number exists."""
    existing, new = env.phone(), env.phone()
    async with env.client() as c:
        await _login(env, c, existing)
    await env.reset_resend_window(existing)
    async with env.client() as c1, env.client() as c2:
        a = await c1.post("/v1/auth/otp/request", json={"phone": existing, "app": "CUSTOMER"})
        b = await c2.post("/v1/auth/otp/request", json={"phone": new, "app": "CUSTOMER"})
    assert a.status_code == b.status_code == 202
    assert set(a.json()) == set(b.json())
    assert {k: v for k, v in a.json().items() if k != "challenge_id"} == {
        k: v for k, v in b.json().items() if k != "challenge_id"
    }


# ------------------------------------------------------------------ OTP rules
async def test_wrong_code_five_times_then_challenge_is_dead(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
        challenge = r.json()["challenge_id"]
        right = env.sms.last_code(phone)
        wrong = "000000" if right != "000000" else "111111"
        remaining = []
        for _ in range(5):
            r = await c.post(
                "/v1/auth/otp/verify",
                json={"challenge_id": challenge, "code": wrong, "device": _device()},
            )
            assert r.json()["code"] == "OTP_INVALID"
            remaining.append(r.json()["remaining_attempts"])
        assert remaining == [4, 3, 2, 1, 0]
        r = await c.post(
            "/v1/auth/otp/verify",
            json={"challenge_id": challenge, "code": right, "device": _device()},
        )
        assert r.status_code == 401
        assert r.json()["code"] == "OTP_EXPIRED"


async def test_expired_code_rejected(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
        challenge = r.json()["challenge_id"]
        await env.db.execute(
            "UPDATE otp_challenges SET expires_at = now() - interval '1 second' WHERE id = $1",
            uuid.UUID(challenge),
        )
        r = await c.post(
            "/v1/auth/otp/verify",
            json={"challenge_id": challenge, "code": env.sms.last_code(phone), "device": _device()},
        )
        assert r.json()["code"] == "OTP_EXPIRED"


async def test_code_is_single_use(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
        body = {
            "challenge_id": r.json()["challenge_id"],
            "code": env.sms.last_code(phone),
            "device": _device(),
        }
        assert (await c.post("/v1/auth/otp/verify", json=body)).status_code == 200
        assert (await c.post("/v1/auth/otp/verify", json=body)).json()["code"] == "OTP_EXPIRED"


async def test_only_hash_of_code_is_stored(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "DRIVER"})
    row = await env.db.fetchrow(
        "SELECT code_hash, app FROM otp_challenges WHERE id = $1",
        uuid.UUID(r.json()["challenge_id"]),
    )
    assert row["app"] == "DRIVER"
    assert env.sms.last_code(phone) not in row["code_hash"]
    assert len(row["code_hash"]) == 64


async def test_resend_limited_to_once_per_minute(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        assert (
            await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
        ).status_code == 202
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
    assert r.status_code == 429
    assert r.json()["code"] == "RATE_LIMITED"
    assert 1 <= int(r.headers["retry-after"]) <= 60
    assert len([m for m in env.sms.messages if m[0] == phone]) == 1


async def test_phone_limit_holds_across_ips(env: AuthEnv) -> None:
    """TC-SEC-006: changing IP does not bypass the per-phone limit."""
    phone = env.phone()
    statuses = []
    for _ in range(2):
        async with env.client(random_ip()) as c:
            r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
            statuses.append(r.status_code)
    assert statuses == [202, 429]


async def test_ip_limit(env: AuthEnv) -> None:
    ip = random_ip()
    statuses = []
    async with env.client(ip) as c:
        for _ in range(21):
            r = await c.post("/v1/auth/otp/request", json={"phone": env.phone(), "app": "CUSTOMER"})
            statuses.append(r.status_code)
    assert statuses.count(202) == 20
    assert statuses[-1] == 429


async def test_sms_failure_makes_challenge_unusable(env: AuthEnv) -> None:
    phone = env.phone()
    env.sms.fail = True
    async with env.client() as c:
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
    assert r.status_code == 503
    assert r.json()["code"] == "PROVIDER_UNAVAILABLE"
    open_rows = await env.db.fetchval(
        "SELECT count(*) FROM otp_challenges WHERE phone_e164 = $1 AND consumed_at IS NULL", phone
    )
    assert open_rows == 0


async def test_rate_limiter_failure_fails_closed(env: AuthEnv) -> None:
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    original = env.app.state.redis
    env.app.state.redis = dead
    try:
        async with env.client() as c:
            r = await c.post("/v1/auth/otp/request", json={"phone": env.phone(), "app": "CUSTOMER"})
        assert r.status_code == 503
        assert env.sms.messages == []
    finally:
        env.app.state.redis = original
        await dead.aclose()


# ------------------------------------------------------------------ tokens and sessions
async def test_refresh_rotates_and_reuse_revokes_family(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        first = await _login(env, c, phone)
        r = await c.post("/v1/auth/token/refresh", json={"refresh_token": first["refresh_token"]})
        assert r.status_code == 200, r.text
        second = r.json()
        assert second["refresh_token"] != first["refresh_token"]
        assert (await c.get("/v1/me", headers=_auth(second))).status_code == 200

        # The first refresh token is used again: treat as stolen.
        r = await c.post("/v1/auth/token/refresh", json={"refresh_token": first["refresh_token"]})
        assert r.status_code == 401
        r = await c.post("/v1/auth/token/refresh", json={"refresh_token": second["refresh_token"]})
        assert r.status_code == 401
        assert (await c.get("/v1/me", headers=_auth(second))).status_code == 401
    user_id = second["user"]["id"]
    audited = await env.db.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action = 'session.refresh_reuse_detected' "
        "AND entity_id = $1",
        user_id,
    )
    assert audited == 1


async def test_logout_revokes_immediately(env: AuthEnv) -> None:
    async with env.client() as c:
        tokens = await _login(env, c, env.phone())
        assert (await c.post("/v1/auth/logout", headers=_auth(tokens))).status_code == 204
        assert (await c.get("/v1/me", headers=_auth(tokens))).status_code == 401
        r = await c.post("/v1/auth/token/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert r.status_code == 401


async def test_sessions_list_and_revoke_other_device(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        phone_a = await _login(env, c, phone)
    async with env.client() as c:  # second device on another IP
        await env.reset_resend_window(phone)
        phone_b = await _login(env, c, phone)
        sessions = (await c.get("/v1/me/sessions", headers=_auth(phone_b))).json()
        assert len(sessions) == 2
        current = [s for s in sessions if s["current"]]
        other = [s for s in sessions if not s["current"]]
        assert len(current) == 1
        assert other[0]["platform"] == "ANDROID"
        r = await c.delete(f"/v1/me/sessions/{other[0]['id']}", headers=_auth(phone_b))
        assert r.status_code == 204
        assert (await c.get("/v1/me", headers=_auth(phone_a))).status_code == 401
        assert (await c.get("/v1/me", headers=_auth(phone_b))).status_code == 200
        r = await c.delete(f"/v1/me/sessions/{uuid.uuid4()}", headers=_auth(phone_b))
        assert r.status_code == 404


async def test_invalid_tokens(env: AuthEnv) -> None:
    async with env.client() as c:
        tokens = await _login(env, c, env.phone())
        claims = pyjwt.decode(tokens["access_token"], options={"verify_signature": False})
        unsigned = pyjwt.encode(claims, key="", algorithm="none")
        expired, _ = env.tokens.issue(
            uuid.UUID(claims["sub"]), uuid.UUID(claims["sid"]), App.CUSTOMER, now=1_000_000
        )
        cases = {
            "missing": {},
            "garbage": {"Authorization": "Bearer abc.def.ghi"},
            "unsigned": {"Authorization": f"Bearer {unsigned}"},
            "basic": {"Authorization": "Basic dXNlcjpwYXNz"},
        }
        for name, headers in cases.items():
            r = await c.get("/v1/me", headers=headers)
            assert r.status_code == 401, name
            assert r.json()["code"] == "UNAUTHENTICATED", name
        r = await c.get("/v1/me", headers={"Authorization": f"Bearer {expired}"})
        assert r.json()["code"] == "TOKEN_EXPIRED"


async def test_device_update(env: AuthEnv) -> None:
    async with env.client() as c:
        tokens = await _login(env, c, env.phone())
        r = await c.put(
            "/v1/me/devices/current",
            headers=_auth(tokens),
            json={"push_token": "fcm-token-1", "app_version": "1.0.1"},
        )
        assert r.status_code == 204
    row = await env.db.fetchrow(
        "SELECT push_token, app_version FROM devices WHERE user_id = $1",
        uuid.UUID(tokens["user"]["id"]),
    )
    assert (row["push_token"], row["app_version"]) == ("fcm-token-1", "1.0.1")


async def test_new_device_login_records_notice_event(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        tokens = await _login(env, c, phone)
    await env.reset_resend_window(phone)
    async with env.client() as c:
        await _login(env, c, phone)
    events = await env.db.fetchval(
        "SELECT count(*) FROM outbox_events WHERE aggregate_id = $1 "
        "AND event_type = 'identity.new_device_login'",
        uuid.UUID(tokens["user"]["id"]),
    )
    assert events == 1


# ------------------------------------------------------------------ app separation
async def test_one_phone_two_apps_separated(env: AuthEnv) -> None:
    """FR-AUTH-04: same users row, separate apps; tokens do not cross apps."""
    phone = env.phone()
    async with env.client() as c:
        customer = await _login(env, c, phone, "CUSTOMER")
    await env.reset_resend_window(phone)
    async with env.client() as c:
        driver = await _login(env, c, phone, "DRIVER")
        assert customer["user"]["id"] == driver["user"]["id"]
        r = await c.get("/v1/driver/profile", headers=_auth(customer))
        assert (r.status_code, r.json()["code"]) == (403, "FORBIDDEN")
        r = await c.get("/v1/customer/profile", headers=_auth(driver))
        assert (r.status_code, r.json()["code"]) == (403, "FORBIDDEN")
        me = (await c.get("/v1/me", headers=_auth(driver))).json()
        assert me["app"] == "DRIVER"


# ------------------------------------------------------------------ drivers
async def test_driver_profile_rules(env: AuthEnv) -> None:
    async with env.client() as c:
        tokens = await _login(env, c, env.phone(), "DRIVER")
        today = dt.date.today()
        base = {
            "full_name": "ሰላም ተስፋዬ",
            "city_id": ADDIS_ABABA,
            "emergency_contact_name": "Tigist Alemu",
            "emergency_contact_phone": "0922000000",
            "accepted_terms_version": "draft-2026-12",
            "accepted_privacy_version": "draft-2026-12",
        }
        young = {**base, "date_of_birth": str(today.replace(year=today.year - 20))}
        r = await c.post("/v1/driver/profile", headers=_auth(tokens), json=young)
        assert r.json()["errors"][0]["code"] == "too_young"
        bad_city = {**base, "date_of_birth": "1990-01-01", "city_id": str(uuid.uuid4())}
        r = await c.post("/v1/driver/profile", headers=_auth(tokens), json=bad_city)
        assert r.json()["errors"][0]["code"] == "unknown_city"
        r = await c.post(
            "/v1/driver/profile",
            headers=_auth(tokens),
            json={**base, "date_of_birth": "1990-01-01"},
        )
        assert r.status_code == 201, r.text
        assert r.json()["status"] == "REGISTERED"
        assert r.json()["emergency_contact_phone"] == "+251922000000"
        me = (await c.get("/v1/me", headers=_auth(tokens))).json()
        assert me["profile_status"] == "DRIVER_REGISTERED"


# ------------------------------------------------------------------ suspension and deletion
async def test_suspended_account_can_sign_in_but_not_act(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        tokens = await _login(env, c, phone)
        await env.db.execute("UPDATE users SET status = 'SUSPENDED' WHERE phone_e164 = $1", phone)
        me = await c.get("/v1/me", headers=_auth(tokens))
        assert me.json()["user"]["status"] == "SUSPENDED"
        r = await c.post(
            "/v1/customer/profile",
            headers=_auth(tokens),
            json={
                "full_name": "Abebe Kebede",
                "accepted_terms_version": "1",
                "accepted_privacy_version": "1",
            },
        )
        assert (r.status_code, r.json()["code"]) == (403, "ACCOUNT_SUSPENDED")


async def test_account_deletion_request(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        tokens = await _login(env, c, phone)
        await env.reset_resend_window(phone)
        r = await c.post("/v1/me/deletion-request/otp", headers=_auth(tokens))
        assert r.status_code == 202, r.text
        challenge = r.json()["challenge_id"]
        r = await c.post(
            "/v1/me/deletion-request",
            headers=_auth(tokens),
            json={
                "challenge_id": challenge,
                "code": "000000" if env.sms.last_code(phone) != "000000" else "111111",
            },
        )
        assert r.json()["code"] == "OTP_INVALID"
        r = await c.post(
            "/v1/me/deletion-request",
            headers=_auth(tokens),
            json={"challenge_id": challenge, "code": env.sms.last_code(phone)},
        )
        assert r.status_code == 202
        assert (await c.get("/v1/me", headers=_auth(tokens))).status_code == 401
    status = await env.db.fetchval("SELECT status FROM users WHERE phone_e164 = $1", phone)
    assert status == "DELETION_REQUESTED"
    audited = await env.db.fetchval(
        "SELECT count(*) FROM audit_logs "
        "WHERE action = 'user.deletion_requested' AND entity_id = $1",
        tokens["user"]["id"],
    )
    assert audited == 1


async def test_login_code_cannot_confirm_deletion(env: AuthEnv) -> None:
    phone = env.phone()
    async with env.client() as c:
        tokens = await _login(env, c, phone)
        await env.reset_resend_window(phone)
        r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
        login_challenge = r.json()["challenge_id"]
        r = await c.post(
            "/v1/me/deletion-request",
            headers=_auth(tokens),
            json={"challenge_id": login_challenge, "code": env.sms.last_code(phone)},
        )
        assert r.json()["code"] == "OTP_EXPIRED"


# ------------------------------------------------------------------ app config and legal versions
async def test_app_config_is_public(env: AuthEnv) -> None:
    """API-014 (CS-01, DS-01, DS-06)."""
    async with env.client() as c:
        r = await c.get("/v1/catalog/app-config")
    assert r.status_code == 200
    body = r.json()
    assert body["min_supported_version"] == {"customer": "1.0.0", "driver": "1.0.0"}
    assert [lang["code"] for lang in body["languages"]] == ["am", "en"]
    assert {"id": ADDIS_ABABA, "name_en": "Addis Ababa", "name_am": "አዲስ አበባ"} in body["cities"]
    # Drafts are shown outside production (the test environment), refused in production.
    assert body["legal"] == {"terms_version": "draft-2026-12", "privacy_version": "draft-2026-12"}
    assert r.headers["cache-control"] == "public, max-age=300"


async def test_profile_requires_current_legal_versions(env: AuthEnv) -> None:
    """FR-AUTH-04: consent counts only for the current published versions."""
    async with env.client() as c:
        tokens = await _login(env, c, env.phone())
        r = await c.post(
            "/v1/customer/profile",
            headers=_auth(tokens),
            json={
                "full_name": "Abebe Kebede",
                "accepted_terms_version": "draft-2026-12",
                "accepted_privacy_version": "2020-01",
            },
        )
    assert (r.status_code, r.json()["code"]) == (409, "LEGAL_VERSION_OUTDATED")
    assert [e["field"] for e in r.json()["errors"]] == ["accepted_privacy_version"]
