"""Profile, saved places and phone change (M6.9): API-006, API-010/011, API-033…036."""

import uuid

import httpx
import pytest

from tests.integration.auth_helpers import AuthEnv
from tests.integration.test_driver_onboarding import _new_driver
from tests.integration.test_driver_review import Env
from tests.integration.test_driver_review import env as env
from tests.integration.test_quotes import _customer, _login

pytestmark = pytest.mark.integration


def _place(label: str = "Shop", **extra: object) -> dict[str, object]:
    return {
        "label": label, "place_type": "SHOP", "lat": 9.0108, "lng": 38.7469,
        "address_text": "Merkato, Addis Ketema", "landmark_note": "Behind the blue mosque",
        "contact_name": "Kebede", "contact_phone": "0911000111",
    } | extra  # fmt: skip


async def _phone_of(env: AuthEnv, auth: dict[str, str], c: httpx.AsyncClient) -> str:
    return str((await c.get("/v1/me", headers=auth)).json()["user"]["phone"])


async def test_saved_places(env: Env) -> None:
    async with env.auth.client() as c:
        auth = await _customer(env.auth, c)
        other = await _customer(env.auth, c)
        r = await c.post("/v1/customer/saved-places", headers=auth, json=_place())
        assert r.status_code == 201, r.text
        place = r.json()
        assert (place["lat"], place["lng"]) == pytest.approx((9.0108, 38.7469))
        assert place["contact_phone"] == "+251911000111"

        # Validation: bad phone, missing lat/lng pair, landmark too long, unknown field.
        for body in (
            _place(contact_phone="12345"),
            _place(landmark_note="x" * 201),
            _place(place_type="CASTLE"),
            _place(extra_field=1),
        ):
            r = await c.post("/v1/customer/saved-places", headers=auth, json=body)
            assert r.status_code == 422, body
        url = f"/v1/customer/saved-places/{place['id']}"
        assert (await c.patch(url, headers=auth, json={"lat": 9.0})).status_code == 422
        assert (await c.patch(url, headers=auth, json={"label": None})).status_code == 422

        r = await c.patch(
            url, headers=auth,
            json={"label": "Main shop", "lat": 9.02, "lng": 38.75, "landmark_note": None},
        )  # fmt: skip
        assert r.status_code == 200, r.text
        assert (r.json()["label"], r.json()["landmark_note"]) == ("Main shop", None)
        assert r.json()["lat"] == pytest.approx(9.02)

        # Other customers cannot see, change or delete it.
        assert (await c.get("/v1/customer/saved-places", headers=other)).json()["items"] == []
        assert (await c.patch(url, headers=other, json={"label": "Mine"})).status_code == 404
        assert (await c.delete(url, headers=other)).status_code == 404

        # At most 20.
        for i in range(19):
            r = await c.post("/v1/customer/saved-places", headers=auth, json=_place(f"P{i}"))
            assert r.status_code == 201, r.text
        r = await c.post("/v1/customer/saved-places", headers=auth, json=_place("One too many"))
        assert (r.status_code, r.json()["code"]) == (409, "SAVED_PLACES_LIMIT")
        listed = (await c.get("/v1/customer/saved-places", headers=auth)).json()
        assert (len(listed["items"]), listed["max"]) == (20, 20)
        assert listed["items"][0]["id"] == place["id"]  # oldest first

        assert (await c.delete(url, headers=auth)).status_code == 204
        assert (await c.delete(url, headers=auth)).status_code == 404
        r = await c.post("/v1/customer/saved-places", headers=auth, json=_place("Room again"))
        assert r.status_code == 201

        # Drivers have no saved places; a customer without a profile gets 404.
        d = await _new_driver(env.auth, c)
        assert (await c.get("/v1/customer/saved-places", headers=d.auth)).status_code in (401, 403)
        bare = await _login(env.auth, c)
        r = await c.post("/v1/customer/saved-places", headers=bare, json=_place())
        assert r.status_code in (403, 404)


async def test_update_me(env: Env) -> None:
    async with env.auth.client() as c:
        auth = await _customer(env.auth, c)
        other = await _customer(env.auth, c)
        email = f"it-{uuid.uuid4().hex[:10]}@example.test"
        r = await c.patch(
            "/v1/me", headers=auth,
            json={"full_name": "  Almaz   Tadesse ", "email": email, "language": "en"},
        )  # fmt: skip
        assert r.status_code == 200, r.text
        user = r.json()["user"]
        assert (user["full_name"], user["email"], user["language"]) == (
            "Almaz Tadesse",
            email,
            "en",
        )
        r = await c.patch("/v1/me", headers=other, json={"email": email.upper()})
        assert (r.status_code, r.json()["code"]) == (409, "EMAIL_IN_USE")
        for body in ({"email": "not-an-email"}, {"full_name": None}, {"language": "fr"},
                     {"phone": "0911111111"}):  # fmt: skip
            assert (await c.patch("/v1/me", headers=auth, json=body)).status_code == 422
        r = await c.patch("/v1/me", headers=auth, json={"email": ""})
        assert r.json()["user"]["email"] is None

        # Profile photo: own clean upload only; replacing or removing it frees the old one.
        d = await _new_driver(env.auth, c)
        first = await d.upload("PROFILE_PHOTO")
        r = await c.patch("/v1/me", headers=d.auth, json={"profile_photo_id": first})
        assert r.status_code == 200, r.text
        assert r.json()["user"]["profile_photo_id"] == first
        r = await c.patch("/v1/me", headers=auth, json={"profile_photo_id": first})
        assert r.status_code == 422  # someone else's file
        second = await d.upload("PROFILE_PHOTO")
        r = await c.patch("/v1/me", headers=d.auth, json={"profile_photo_id": second})
        assert r.json()["user"]["profile_photo_id"] == second
        status = await env.auth.db.fetchval(
            "SELECT status FROM files WHERE id = $1", uuid.UUID(first)
        )
        assert status == "UPLOADED"  # released; the stale-upload purge deletes it
        r = await c.patch("/v1/me", headers=d.auth, json={"profile_photo_id": None})
        assert r.json()["user"]["profile_photo_id"] is None

        # A driver's name is fixed once the application is submitted.
        r = await c.patch("/v1/me", headers=d.auth, json={"full_name": "Selam T. Bekele"})
        assert r.status_code == 200, r.text
        await env.auth.db.execute(
            "UPDATE drivers SET status = 'ACTIVE' FROM users"
            " WHERE drivers.user_id = users.id AND users.full_name = 'Selam T. Bekele'"
            " AND users.phone_e164 = $1",
            await _phone_of(env.auth, d.auth, c),
        )
        r = await c.patch("/v1/me", headers=d.auth, json={"full_name": "Someone Else"})
        assert (r.status_code, r.json()["code"]) == (409, "NAME_LOCKED")
        r = await c.patch("/v1/me", headers=d.auth, json={"language": "am"})
        assert r.status_code == 200  # other fields still change


async def test_phone_change(env: Env) -> None:
    a = env.auth
    async with a.client() as c:
        auth = await _customer(a, c)
        old = await _phone_of(a, auth, c)
        second_device = await _login_again(a, c, old)
        new = a.phone()

        r = await c.post("/v1/me/phone-change/request", headers=auth, json={"new_phone": old})
        assert r.status_code == 422  # the same number
        await a.reset_phone_limits(old)
        r = await c.post("/v1/me/phone-change/request", headers=auth, json={"new_phone": new})
        assert r.status_code == 202, r.text
        ids = r.json()
        old_code, new_code = a.sms.last_code(old), a.sms.last_code(new)
        assert old_code
        assert new_code

        body = {
            "new_phone": new, "old_challenge_id": ids["old_challenge_id"], "old_code": old_code,
            "new_challenge_id": ids["new_challenge_id"],
            "new_code": "000000" if new_code != "000000" else "111111",
        }  # fmt: skip
        r = await c.post("/v1/me/phone-change/confirm", headers=auth, json=body)
        assert r.json()["code"] == "OTP_INVALID"
        assert await _phone_of(a, auth, c) == old

        # Codes swapped between the numbers are refused.
        await a.reset_phone_limits(old)
        await a.reset_phone_limits(new)
        ids = (
            await c.post("/v1/me/phone-change/request", headers=auth, json={"new_phone": new})
        ).json()
        old_code, new_code = a.sms.last_code(old), a.sms.last_code(new)
        swapped = body | {
            "old_challenge_id": ids["new_challenge_id"], "old_code": new_code,
            "new_challenge_id": ids["old_challenge_id"], "new_code": old_code,
        }  # fmt: skip
        r = await c.post("/v1/me/phone-change/confirm", headers=auth, json=swapped)
        assert r.json()["code"] == "OTP_EXPIRED", r.text
        await a.reset_phone_limits(old)
        await a.reset_phone_limits(new)
        ids = (
            await c.post("/v1/me/phone-change/request", headers=auth, json={"new_phone": new})
        ).json()
        good = body | {
            "old_challenge_id": ids["old_challenge_id"], "old_code": a.sms.last_code(old),
            "new_challenge_id": ids["new_challenge_id"], "new_code": a.sms.last_code(new),
        }  # fmt: skip
        r = await c.post("/v1/me/phone-change/confirm", headers=auth, json=good)
        assert r.status_code == 200, r.text
        assert r.json()["user"]["phone"] == new
        assert (await c.get("/v1/me", headers=second_device)).status_code == 401
        audit = await a.db.fetchval(
            "SELECT count(*) FROM audit_logs WHERE action = 'user.phone_changed'"
            " AND entity_id = (SELECT id::text FROM users WHERE phone_e164 = $1)",
            new,
        )
        assert audit == 1

        # A number that already has an account: told only after both codes are right.
        taken_auth = await _customer(a, c)
        taken = await _phone_of(a, taken_auth, c)
        await a.reset_phone_limits(new)
        await a.reset_phone_limits(taken)
        ids = (
            await c.post("/v1/me/phone-change/request", headers=auth, json={"new_phone": taken})
        ).json()
        r = await c.post(
            "/v1/me/phone-change/confirm", headers=auth,
            json={"new_phone": taken, "old_challenge_id": ids["old_challenge_id"],
                  "old_code": a.sms.last_code(new), "new_challenge_id": ids["new_challenge_id"],
                  "new_code": a.sms.last_code(taken)},
        )  # fmt: skip
        assert (r.status_code, r.json()["code"]) == (409, "PHONE_IN_USE")
        assert await _phone_of(a, auth, c) == new


async def _login_again(env: AuthEnv, c: httpx.AsyncClient, phone: str) -> dict[str, str]:
    """A second session for the same account (another device)."""
    await env.reset_resend_window(phone)
    r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": "CUSTOMER"})
    assert r.status_code == 202, r.text
    r = await c.post(
        "/v1/auth/otp/verify",
        json={
            "challenge_id": r.json()["challenge_id"], "code": env.sms.last_code(phone),
            "device": {"install_id": f"i-{uuid.uuid4()}", "platform": "ANDROID",
                       "app_version": "1.0.0"},
        },
    )  # fmt: skip
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
