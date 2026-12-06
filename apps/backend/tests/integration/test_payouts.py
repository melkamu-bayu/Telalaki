"""Finance and payouts (M6.8): adjustments with maker-checker (API-278/279), payout methods
with OTP and cooling (API-087…089), payout requests (API-090/091), batches with manual bank
transfer (API-280…283), holds, cash reconciliation and payments (API-270/276/277)."""

import csv
import datetime as dt
import io
import uuid
from collections.abc import AsyncIterator, Callable

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.modules.notifications.api import Delivery, process_outbox
from tests.integration.test_admin_auth import _enrol, _login, _step_up
from tests.integration.test_dispatch import _driver
from tests.integration.test_driver_onboarding import Driver
from tests.integration.test_driver_review import Env, Staff
from tests.integration.test_driver_review import env as env
from tests.integration.test_trip_progress import _assigned
from tests.integration.test_trips import _key

pytestmark = pytest.mark.integration
WALLET_PHONE = "0911223344"


@pytest.fixture
async def factory() -> AsyncIterator[Callable[[], AsyncSession]]:
    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        yield db.create_session_factory(engine)
    finally:
        await engine.dispose()


class Finance(Staff):
    """A finance officer who can also step up (execute, transfer file)."""

    def __init__(self, env: Env, c: httpx.AsyncClient, token: str, enrolled: object) -> None:
        super().__init__(c, token)
        self.env, self.enrolled, self.token = env, enrolled, token

    async def step_up(self) -> None:
        await _step_up(self.env.admin, self.c, self.enrolled, self.token)  # type: ignore[arg-type]


async def _finance(env: Env, c: httpx.AsyncClient, role: str = "FINANCE_OFFICER") -> Finance:
    enrolled = await _enrol(env.admin, c, role)
    return Finance(env, c, await _login(env.admin, c, enrolled), enrolled)


async def _credit(maker: Finance, checker: Finance, driver_id: str, amount: int) -> None:
    r = await maker.post(
        "/finance/adjustments",
        {"account_type": "DRIVER_WALLET", "user_id": driver_id, "amount": amount,
         "reason": "Test credit for a payout"},
    )  # fmt: skip
    assert r.status_code == 201, r.text
    r = await checker.post(f"/finance/adjustments/{r.json()['id']}/approve", {})
    assert r.status_code == 200, r.text


async def _add_method(env: Env, d: Driver, driver_id: str, *, ready: bool = True) -> dict:
    phone = await env.auth.db.fetchval(
        "SELECT phone_e164 FROM users WHERE id = $1", uuid.UUID(driver_id)
    )
    await env.auth.reset_resend_window(phone)
    r = await d.send("POST", "/payout-methods/otp")
    assert r.status_code == 202, r.text
    body = {
        "challenge_id": r.json()["challenge_id"], "code": env.auth.sms.last_code(phone),
        "method_type": "TELEBIRR", "account_name": "Abebe Kebede",
        "account_number": WALLET_PHONE,
    }  # fmt: skip
    r = await d.send("POST", "/payout-methods", body)
    assert r.status_code == 201, r.text
    if ready:
        await env.auth.db.execute(
            "UPDATE payout_methods SET usable_from = now() - interval '1 minute' WHERE id = $1",
            uuid.UUID(r.json()["id"]),
        )
    return dict(r.json())


async def _balance(d: Driver) -> int:
    return int((await d.get("/wallet")).json()["balance"]["amount"])


async def test_adjustment_payout_request_and_manual_bank_batch(
    env: Env, factory: Callable[[], AsyncSession]
) -> None:
    async with env.auth.client() as c:
        d, driver_id = await _driver(env.auth, c, None)
        maker, checker = await _finance(env, c), await _finance(env, c)
        state = (await d.get("/payouts")).json()["payable"]
        assert (state["can_request"], state["reason"]) == (False, "PAYOUT_METHOD_REQUIRED")

        # Maker-checker adjustment (API-278/279).
        r = await maker.post(
            "/finance/adjustments",
            {"account_type": "DRIVER_WALLET", "user_id": driver_id, "amount": 80_000,
             "reason": "Goodwill credit after a fare dispute"},
        )  # fmt: skip
        assert r.status_code == 201, r.text
        adjustment = r.json()
        assert adjustment["status"] == "PROPOSED"
        assert await _balance(d) == 0  # not posted yet
        r = await maker.post(f"/finance/adjustments/{adjustment['id']}/approve", {})
        assert (r.status_code, r.json()["code"]) == (403, "MAKER_CHECKER")
        r = await checker.post(f"/finance/adjustments/{adjustment['id']}/approve", {})
        assert r.status_code == 200, r.text
        assert r.json()["transaction_id"] is not None
        assert await _balance(d) == 80_000
        r = await checker.post(f"/finance/adjustments/{adjustment['id']}/approve", {})
        assert (r.status_code, r.json()["code"]) == (409, "INVALID_STATE_TRANSITION")
        bogus = {"account_type": "DRIVER_WALLET", "user_id": str(uuid.uuid4()), "amount": 5,
                 "reason": "Nobody at all here"}  # fmt: skip
        assert (await maker.post("/finance/adjustments", bogus)).status_code == 422

        # Payout method: OTP, masked, 24 h cooling (API-087/088).
        phone = await env.auth.db.fetchval(
            "SELECT phone_e164 FROM users WHERE id = $1", uuid.UUID(driver_id)
        )
        await env.auth.reset_resend_window(phone)
        challenge = (await d.send("POST", "/payout-methods/otp")).json()["challenge_id"]
        wrong = "000000" if env.auth.sms.last_code(phone) != "000000" else "111111"
        body = {"challenge_id": challenge, "code": wrong, "method_type": "TELEBIRR",
                "account_name": "Abebe Kebede", "account_number": WALLET_PHONE}  # fmt: skip
        r = await d.send("POST", "/payout-methods", body)
        assert r.json()["code"] == "OTP_INVALID"
        r = await d.send("POST", "/payout-methods", body | {"code": env.auth.sms.last_code(phone)})
        assert r.status_code == 201, r.text
        method = r.json()
        assert (method["account_last4"], method["is_default"]) == ("3344", True)
        usable = dt.datetime.fromisoformat(method["usable_from"])
        assert usable > dt.datetime.now(dt.UTC) + dt.timedelta(hours=23)
        listed = (await d.get("/payout-methods")).text
        assert "911223344" not in listed  # only the last four digits
        r = await d.send("POST", "/payouts", {})
        assert r.status_code == 400  # Idempotency-Key required
        r = await c.post("/v1/driver/payouts", headers=d.auth | _key(), json={})
        assert r.json()["code"] == "PAYOUT_METHOD_COOLING"

        await env.auth.db.execute(
            "UPDATE payout_methods SET usable_from = now() - interval '1 minute' WHERE id = $1",
            uuid.UUID(method["id"]),
        )
        r = await c.post("/v1/driver/payouts", headers=d.auth | _key(), json={"amount": 1000})
        assert r.json()["code"] == "PAYOUT_AMOUNT_NOT_ALLOWED"  # below the 500 ETB minimum
        key = _key()
        r = await c.post("/v1/driver/payouts", headers=d.auth | key, json={"amount": 60_000})
        assert r.status_code == 201, r.text
        payout = r.json()
        assert (payout["status"], payout["amount"]["amount"]) == ("PENDING", 60_000)
        again = await c.post("/v1/driver/payouts", headers=d.auth | key, json={"amount": 60_000})
        assert again.json()["id"] == payout["id"]
        assert await _balance(d) == 20_000  # reserved at once
        r = await c.post("/v1/driver/payouts", headers=d.auth | _key(), json={})
        assert r.status_code == 429  # one request a day
        r = await d.send("DELETE", f"/payout-methods/{method['id']}")
        assert r.json()["code"] == "PAYOUT_METHOD_IN_USE"

        # Batch: generate (maker), approve (checker), execute with step-up, pay, record.
        r = await maker.post("/finance/payout-batches")
        assert r.status_code == 201, r.text
        batch = r.json()
        mine = [p for p in batch["payouts"] if p["driver_id"] == driver_id]
        assert [p["id"] for p in mine] == [payout["id"]]  # the 200 ETB left is below minimum
        assert (
            await maker.post(f"/finance/payout-batches/{batch['id']}/approve")
        ).status_code == 403
        r = await checker.post(f"/finance/payout-batches/{batch['id']}/approve")
        assert r.json()["status"] == "APPROVED"
        r = await maker.post(f"/finance/payout-batches/{batch['id']}/execute")
        assert r.json()["code"] == "REAUTH_REQUIRED"
        await maker.step_up()
        r = await maker.post(f"/finance/payout-batches/{batch['id']}/execute")
        assert r.status_code == 200, r.text
        assert (r.json()["status"], r.json()["execution_method"]) == (
            "PROCESSING",
            "MANUAL_BANK_FILE",
        )
        r = await maker.get(f"/finance/payout-batches/{batch['id']}/transfer-file")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/csv")
        rows = list(csv.DictReader(io.StringIO(r.text)))
        row = next(x for x in rows if x["payout_id"] == payout["id"])
        assert (row["account_number"], row["amount_etb"]) == ("+251911223344", "600.00")

        result = f"/finance/payouts/{payout['id']}/result"
        assert (await maker.post(result, {"outcome": "SUCCEEDED"})).status_code == 422
        r = await maker.post(result, {"outcome": "SUCCEEDED", "bank_reference": "FT26340ABC"})
        assert r.status_code == 200, r.text
        assert (r.json()["status"], r.json()["provider_reference"]) == ("SUCCEEDED", "FT26340ABC")
        assert (
            await maker.post(result, {"outcome": "SUCCEEDED", "bank_reference": "X12"})
        ).status_code == 409
        detail = (await checker.get(f"/finance/payout-batches/{batch['id']}")).json()
        if all(p["status"] == "SUCCEEDED" for p in detail["payouts"]):
            assert detail["status"] == "COMPLETED"
        assert await _balance(d) == 20_000
        history = (await d.get("/payouts")).json()["items"]
        assert history[0]["status"] == "SUCCEEDED"
        assert (await d.send("DELETE", f"/payout-methods/{method['id']}")).status_code == 204

        # Statement (API-277) and cash reconciliation (API-276).
        recon = (await checker.get("/finance/cash-reconciliation")).json()
        me = next(x for x in recon["items"] if x["driver_id"] == driver_id)
        assert me["balance"]["amount"] == 20_000
        assert me["adjustments"]["amount"] == 80_000
        assert me["payouts"]["amount"] == -60_000
        statement = (
            await checker.get(f"/finance/ledger/accounts/{me['wallet_account_id']}/entries")
        ).json()
        assert [x["type"] for x in statement["items"]] == ["PAYOUT", "MANUAL_ADJUSTMENT"]
        assert (await checker.get("/finance/payments")).status_code == 200
        assert (await maker.get("/finance/adjustments", status="APPROVED")).status_code == 200
        dispatcher = await _finance(env, c, "DISPATCHER")
        assert (await dispatcher.get("/finance/payout-batches")).status_code == 403

    await process_outbox(factory, dt.datetime.now(dt.UTC), Delivery())
    codes = {
        r["event_code"]
        for r in await env.auth.db.fetch(
            "SELECT event_code FROM notifications WHERE user_id = $1", uuid.UUID(driver_id)
        )
    }
    assert {"payout_method.added", "payout.succeeded"} <= codes


async def test_holds_cancelled_and_failed_batches(
    env: Env, factory: Callable[[], AsyncSession]
) -> None:
    async with env.auth.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env.auth, c)
        maker, checker = await _finance(env, c), await _finance(env, c)
        await _credit(maker, checker, driver_id, 100_000)
        await _add_method(env, d, driver_id)

        # An open incident holds the trip's earning (DOC-16 §10).
        await env.auth.db.execute(
            "UPDATE trips SET driver_earning_santim = 30000 WHERE id = $1", uuid.UUID(trip_id)
        )
        r = await c.post(
            f"/v1/trips/{trip_id}/incidents",
            headers=customer,
            json={"incident_type": "OTHER", "description": "Driver was rude at pickup"},
        )
        assert r.status_code == 201, r.text
        state = (await d.get("/payouts")).json()["payable"]
        assert (state["balance"]["amount"], state["held"]["amount"]) == (100_000, 30_000)
        assert state["payable"]["amount"] == 70_000

        # The weekly-style batch pays the payable balance; cancelling returns it.
        batch = (await maker.post("/finance/payout-batches")).json()
        mine = next(p for p in batch["payouts"] if p["driver_id"] == driver_id)
        assert (mine["amount"]["amount"], mine["requested_by"]) == (70_000, "ADMIN")
        assert await _balance(d) == 30_000
        r = await maker.post(
            f"/finance/payout-batches/{batch['id']}/cancel", {"reason": "Wrong period"}
        )
        assert r.json()["status"] == "CANCELLED"
        assert await _balance(d) == 100_000

        batch = (await maker.post("/finance/payout-batches")).json()
        mine = next(p for p in batch["payouts"] if p["driver_id"] == driver_id)
        await checker.post(f"/finance/payout-batches/{batch['id']}/approve")
        await checker.step_up()
        r = await checker.post(f"/finance/payout-batches/{batch['id']}/execute")
        assert r.status_code == 200, r.text  # the checker may execute; the maker approved nothing
        r = await checker.post(
            f"/finance/payouts/{mine['id']}/result",
            {"outcome": "FAILED", "failure_reason": "Account name does not match"},
        )
        assert r.json()["status"] == "FAILED"
        assert await _balance(d) == 100_000  # back in the wallet
        detail = (await checker.get(f"/finance/payout-batches/{batch['id']}")).json()
        if len(detail["payouts"]) == 1:
            assert detail["status"] == "PARTIALLY_FAILED"

    await process_outbox(factory, dt.datetime.now(dt.UTC), Delivery())
    failed = await env.auth.db.fetchval(
        "SELECT count(*) FROM notifications WHERE user_id = $1 AND event_code = 'payout.failed'",
        uuid.UUID(driver_id),
    )
    assert failed >= 1
