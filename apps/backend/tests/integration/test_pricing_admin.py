"""Admin pricing (M4.4): FR-ADM-PRC-01/02/06/07, TC-ADM-050, TC-PRC-006, DOC-16 §16.2/§16.4.

Publishing changes the city's active rule set, so the ``restore`` fixture snapshots the
pricing tables first and puts them back exactly afterwards (with the migrator role).
"""

import datetime as dt
import os
import uuid
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import httpx
import pytest

from telalaki.core.errors import AppError
from telalaki.modules.admin.api import AdminPrincipal
from telalaki.modules.pricing.admin import publish
from telalaki.modules.pricing.admin_schemas import PublishIn
from tests.integration.test_driver_review import Env, Staff, _staff
from tests.integration.test_driver_review import env as env
from tests.integration.test_quotes import _customer, _furniture_body

pytestmark = pytest.mark.integration
ADDIS_ABABA = "01a24767-e9ef-72dd-8284-95d23f8c37f2"
SET_COLUMNS = (
    "status, effective_from, effective_to, is_placeholder, approved_by, approval_reason, "
    "published_by, published_at, lock_version, editors"
)


@pytest.fixture
async def restore(env: Env) -> AsyncIterator[None]:
    db = await asyncpg.connect(
        os.environ["MIGRATOR_DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://", 1)
    )
    sets = await db.fetch(f"SELECT id, {SET_COLUMNS} FROM price_rule_sets")  # noqa: S608
    commissions = await db.fetch("SELECT id, effective_to FROM commission_rules")
    try:
        yield
    finally:
        set_ids = [r["id"] for r in sets]
        commission_ids = [r["id"] for r in commissions]
        async with db.transaction():
            await db.execute(
                "DELETE FROM quotes WHERE NOT (rule_set_id = ANY($1)) "
                "OR NOT (commission_rule_id = ANY($2))",
                set_ids,
                commission_ids,
            )
            await db.execute("DELETE FROM price_rule_sets WHERE NOT (id = ANY($1))", set_ids)
            await db.execute(
                "DELETE FROM commission_rules WHERE NOT (id = ANY($1))", commission_ids
            )
            await db.execute("UPDATE price_rule_sets SET status = 'RETIRED'")  # free the index
            for r in sets:
                await db.execute(
                    "UPDATE price_rule_sets SET status=$2, effective_from=$3, effective_to=$4, "
                    "is_placeholder=$5, approved_by=$6, approval_reason=$7, published_by=$8, "
                    "published_at=$9, lock_version=$10, editors=$11 WHERE id=$1",
                    *r.values(),
                )
            for r in commissions:
                await db.execute(
                    "UPDATE commission_rules SET effective_to = $2 WHERE id = $1", *r.values()
                )
        await db.close()


class Pricing:
    def __init__(self, staff: Staff) -> None:
        self.s = staff

    async def send(
        self, method: str, path: str, body: Any = None, etag: str | None = None
    ) -> httpx.Response:
        headers = dict(self.s.h)
        if etag is not None:
            headers["If-Match"] = etag
        return await self.s.c.request(
            method, f"/v1/admin/pricing{path}", json=body, headers=headers
        )


def _rules_body(detail: dict[str, Any], **changes: Any) -> dict[str, Any]:
    rules = [dict(r) for r in detail["rules"]]
    for r in rules:
        r.update(changes.get(r["vehicle_category"], {}))
    return {
        "notes": "integration test",
        "rules": rules,
        "adjustments": detail["adjustments"],
        "reason": "Integration test change",
    }


async def _admin_id(env: Env, staff: Staff) -> uuid.UUID:
    r = await staff.c.get("/v1/admin/me", headers=staff.h)
    assert r.status_code == 200, r.text
    return uuid.UUID(r.json()["id"])


async def test_maker_checker_publish_and_simulator(env: Env, restore: None) -> None:
    async with env.auth.client() as c:
        ops = Pricing(await _staff(env, c, "OPERATIONS_MANAGER"))  # pricing.edit
        finance = Pricing(await _staff(env, c, "FINANCE_OFFICER"))  # pricing.approve
        boss = Pricing(await _staff(env, c, "SUPER_ADMIN"))
        customer = await _customer(env.auth, c)
        cargo = {
            i["code"]: i["id"]
            for i in (await c.get("/v1/catalog/cargo-categories", headers=customer)).json()["items"]
        }
        body = _furniture_body(cargo)
        before = (await c.post("/v1/quotes", headers=customer, json=body)).json()
        old_pickup = next(o for o in before["options"] if o["vehicle_category"]["code"] == "PICKUP")

        listing = (await ops.send("GET", f"/rule-sets?city_id={ADDIS_ABABA}")).json()
        assert listing["production"] is False
        active = next(s for s in listing["items"] if s["status"] == "ACTIVE")

        r = await ops.send("POST", "/rule-sets", {"city_id": ADDIS_ABABA})
        assert r.status_code == 201, r.text
        draft, tag = r.json(), r.headers["etag"]
        assert draft["status"] == "DRAFT"
        assert draft["is_placeholder"] is True
        assert draft["version"] > active["version"]
        assert {x["vehicle_category"] for x in draft["rules"]} >= {"MOTORCYCLE", "PICKUP"}
        assert draft["can_publish"] is False  # the maker never can
        path = f"/rule-sets/{draft['id']}"

        change = _rules_body(draft, PICKUP={"base_fare_santim": 31_000})
        assert (await ops.send("PUT", path, change)).status_code == 428
        r = await ops.send("PUT", path, change, '"rs-stale"')
        assert (r.status_code, r.json()["code"]) == (412, "VERSION_CONFLICT")
        r = await ops.send("PUT", path, change, tag)
        assert r.status_code == 200, r.text
        assert r.headers["etag"] != tag
        tag = r.headers["etag"]
        bad = _rules_body(r.json(), PICKUP={"night_start": "22:00:00"})
        assert (await ops.send("PUT", path, bad, tag)).json()["errors"][0]["code"] == "incomplete"

        # Simulator (FR-ADM-PRC-06): the active result equals the customer quote (§16.4).
        r = await ops.send("POST", "/simulate", {**body, "rule_set_id": draft["id"]})
        assert r.status_code == 200, r.text
        sim = r.json()
        sim_active = next(o for o in sim["active"] if o["vehicle_category"]["code"] == "PICKUP")
        sim_draft = next(o for o in sim["draft"] if o["vehicle_category"]["code"] == "PICKUP")
        assert sim_active["breakdown"] == old_pickup["breakdown"]
        assert sim_active["total"] == old_pickup["total"]
        assert sim_active["quote_id"] is None  # nothing stored
        assert sim_draft["breakdown"][0]["amount"]["amount"] == 31_000

        # The super admin changes the fees and so becomes a maker too.
        parking = {"code": "PARKING", "label_en": "Parking", "label_am": "ፓርኪንግ",
                   "amount_santim": 1_000, "service_types": ["FURNITURE"],
                   "commission_applicable": False}  # fmt: skip
        fees = {"items": [parking], "reason": "Parking fee test"}
        r = await boss.send("PUT", f"{path}/fee-items", fees, tag)
        assert r.status_code == 200, r.text
        tag = r.headers["etag"]
        assert r.json()["fee_items"][0]["service_types"] == ["FURNITURE"]
        r = await boss.send("POST", f"{path}/publish", {"reason": "Looks fine"}, tag)
        assert (r.status_code, r.json()["code"]) == (403, "MAKER_CHECKER_REQUIRED")
        r = await ops.send("POST", f"{path}/publish", {"reason": "Looks fine"}, tag)
        assert r.status_code == 403  # no pricing.approve

        detail = (await finance.send("GET", path)).json()
        assert detail["can_publish"] is True
        r = await finance.send("POST", f"{path}/publish", {"reason": "Checked against sheet"}, tag)
        assert r.status_code == 200, r.text
        published = r.json()
        assert (published["status"], published["is_placeholder"]) == ("ACTIVE", True)
        assert published["published_by"] == str(await _admin_id(env, finance.s))
        r = await finance.send("POST", f"{path}/publish", {"reason": "Again"}, r.headers["etag"])
        assert (r.status_code, r.json()["code"]) == (409, "INVALID_STATE_TRANSITION")
        retired = (await ops.send("GET", f"/rule-sets/{active['id']}")).json()
        assert retired["status"] == "RETIRED"
        assert retired["effective_to"] is not None

        # New quotes use the new version; the earlier quote keeps its own (§16.2).
        after = (await c.post("/v1/quotes", headers=customer, json=body)).json()
        new_pickup = next(o for o in after["options"] if o["vehicle_category"]["code"] == "PICKUP")
        lines = {x["code"]: x["amount"]["amount"] for x in new_pickup["breakdown"]}
        assert lines["BASE_FARE"] == 31_000
        assert lines["FEE:PARKING"] == 1_000
    rows = await env.auth.db.fetch(
        "SELECT q.total_santim, s.version FROM quotes q JOIN price_rule_sets s "
        "ON s.id = q.rule_set_id WHERE q.id = ANY($1::uuid[])",
        [old_pickup["quote_id"], new_pickup["quote_id"]],
    )
    assert {(r["total_santim"], r["version"]) for r in rows} == {
        (old_pickup["total"]["amount"], active["version"]),
        (new_pickup["total"]["amount"], published["version"]),
    }


async def test_placeholder_guard_on_publish(env: Env, restore: None) -> None:
    """TC-ADM-050 / TC-PRC-006: production never publishes placeholder prices."""
    async with env.auth.client() as c:
        ops = Pricing(await _staff(env, c, "OPERATIONS_MANAGER"))
        finance = Pricing(await _staff(env, c, "FINANCE_OFFICER"))
        r = await ops.send("POST", "/rule-sets", {"city_id": ADDIS_ABABA})
        draft, tag = r.json(), r.headers["etag"]
        path = f"/rule-sets/{draft['id']}/publish"
        r = await finance.send("POST", path, {"approve_prices": True, "reason": "ok"}, tag)
        assert r.status_code == 422  # approval needs a reason citing the Owner
        checker = await _admin_id(env, finance.s)

    principal = AdminPrincipal(
        admin_id=checker,
        session_id=uuid.uuid4(),
        email="checker@example.test",
        full_name="Checker",
        session_expires_at=dt.datetime.now(dt.UTC) + dt.timedelta(hours=1),
        permissions={"pricing.approve": None, "pricing.view": None},
    )
    factory = env.auth.app.state.session_factory
    async with factory() as session:
        with pytest.raises(AppError) as exc:
            await publish(
                session, principal, uuid.UUID(draft["id"]),
                PublishIn(reason="Checked"), tag, production=True, ip=None,
            )  # fmt: skip
    assert (exc.value.status, exc.value.code) == (409, "PRICING_NOT_APPROVED")
    async with factory() as session:
        out, _ = await publish(
            session, principal, uuid.UUID(draft["id"]),
            PublishIn(approve_prices=True, reason="Owner approval memo OWN-2026-12-05"),
            tag, production=True, ip=None,
        )  # fmt: skip
    assert (out.status, out.is_placeholder, out.approved_by) == ("ACTIVE", False, checker)
    assert out.approval_reason == "Owner approval memo OWN-2026-12-05"
    action = await env.auth.db.fetchval(
        "SELECT action FROM audit_logs WHERE entity_id = $1 ORDER BY occurred_at DESC LIMIT 1",
        draft["id"],
    )
    assert action == "pricing.prices_approved"


async def test_commission_versions(env: Env, restore: None) -> None:
    """FR-ADM-PRC-02: a new commission applies from now; the replaced one ends."""
    async with env.auth.client() as c:
        ops = Pricing(await _staff(env, c, "OPERATIONS_MANAGER"))
        finance = Pricing(await _staff(env, c, "FINANCE_OFFICER"))
        change = {"commission_bps": 1_600, "service_fee_santim": 0, "reason": "Test change"}
        r = await ops.send("POST", f"/commission-rules?city_id={ADDIS_ABABA}", change)
        assert r.status_code == 403
        r = await finance.send("POST", f"/commission-rules?city_id={ADDIS_ABABA}", change)
        assert r.status_code == 201, r.text
        assert (r.json()["commission_bps"], r.json()["vehicle_category"]) == (1_600, None)
        rules = (await ops.send("GET", f"/commission-rules?city_id={ADDIS_ABABA}")).json()["items"]
        assert rules[0]["commission_bps"] == 1_600
        assert rules[0]["effective_to"] is None
        assert all(x["effective_to"] is not None for x in rules[1:])

        customer = await _customer(env.auth, c)
        cargo = {
            i["code"]: i["id"]
            for i in (await c.get("/v1/catalog/cargo-categories", headers=customer)).json()["items"]
        }
        quote = (await c.post("/v1/quotes", headers=customer, json=_furniture_body(cargo))).json()
    pickup = next(o for o in quote["options"] if o["suitable"])
    bps = await env.auth.db.fetchval(
        "SELECT breakdown->>'commission_bps' FROM quotes WHERE id = $1",
        uuid.UUID(pickup["quote_id"]),
    )
    assert bps == "1600"


async def test_reference_needs_only_pricing_view(env: Env) -> None:
    async with env.auth.client() as c:
        finance = Pricing(await _staff(env, c, "FINANCE_OFFICER"))  # no config.catalog
        r = await finance.send("GET", f"/reference?city_id={ADDIS_ABABA}")
        assert r.status_code == 200, r.text
        ref = r.json()
        vehicles = {v["code"]: v for v in ref["vehicle_categories"]}
        assert vehicles["PICKUP"]["active_in_city"] is True
        assert vehicles["TRUCK_MEDIUM"]["active_in_city"] is False
        assert {s["code"] for s in ref["service_types"]} >= {"EXPRESS", "FURNITURE"}
        cargo = {x["code"] for x in ref["cargo_categories"]}
        assert "FURNITURE" in cargo
        assert all(len(x["id"]) == 36 for x in ref["cargo_categories"])
        support = Pricing(await _staff(env, c, "SUPPORT_AGENT"))
        assert (await support.send("GET", f"/reference?city_id={ADDIS_ABABA}")).status_code == 403
