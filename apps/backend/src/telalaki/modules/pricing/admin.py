"""Admin pricing (API-260…265, API-269): versioned rule sets with maker-checker, the
approved-fee catalogue, commission rules and the price simulator.

- Only DRAFT sets change. Every change needs ``If-Match`` with the current ETag (DOC-10 §7)
  and records its author in ``editors``.
- Publishing needs ``pricing.approve`` from an admin who is not among the draft's editors
  (DOC-12 §5 maker-checker). It activates the draft now and retires the previous set; quotes
  and trips keep the set they were priced with (DOC-16 §16 criterion 2).
- Clearing the placeholder flag happens only while publishing, with a reason (DOC-16 §17.4).
  In production a placeholder set is never published (409 ``PRICING_NOT_APPROVED``); there is
  no switch for this.
- Scheduling a future activation needs the job runner (FR-SYS-07), which is not built yet:
  publishing is immediate.
"""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.admin.api import AdminPrincipal
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.catalog.api import list_cargo, list_service_types, service_type_ids
from telalaki.modules.fleet.api import quotable_categories, vehicle_category_ids
from telalaki.modules.pricing import errors
from telalaki.modules.pricing.admin_schemas import (
    AdjustmentOut,
    CommissionIn,
    CommissionOut,
    CommissionsOut,
    FeeItemOut,
    FeeItemsPut,
    PricingReferenceOut,
    PublishIn,
    ReferenceCargoOut,
    ReferenceCategoryOut,
    ReferenceServiceOut,
    RuleOut,
    RuleSetCreate,
    RuleSetOut,
    RuleSetPut,
    RuleSetsOut,
    RuleSetSummaryOut,
    SimulateIn,
    SimulationOut,
)
from telalaki.modules.pricing.models import (
    CommissionRule,
    PriceFeeItem,
    PriceRule,
    PriceRuleSet,
    PriceServiceAdjustment,
)
from telalaki.modules.pricing.quoting import active_rule_set, evaluate, prepare

VIEW, EDIT, APPROVE = "pricing.view", "pricing.edit", "pricing.approve"
RULE_FIELDS = tuple(f for f in RuleOut.model_fields if f != "vehicle_category")


# ------------------------------------------------------------------------------ helpers
def _forbidden() -> AppError:
    return AppError(403, "FORBIDDEN", "Forbidden")


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Rule set not found")


def _not_draft() -> AppError:
    return AppError(409, "INVALID_STATE_TRANSITION", "Only a draft can be changed or published")


def etag(rule_set: PriceRuleSet) -> str:
    return f'"rs-{rule_set.id}-{rule_set.lock_version}"'


def _check_if_match(rule_set: PriceRuleSet, if_match: str | None) -> None:
    """DOC-10 §7: 428 without If-Match, 412 when someone else changed the draft first."""
    if if_match is None:
        raise AppError(428, "PRECONDITION_REQUIRED", "Send If-Match with the current ETag")
    if if_match.strip() != etag(rule_set):
        raise AppError(412, "VERSION_CONFLICT", "The draft was changed by someone else; reload it")


async def _audit(
    session: AsyncSession,
    principal: AdminPrincipal,
    action: str,
    entity: str,
    entity_id: uuid.UUID,
    before: dict[str, Any] | None,
    after: dict[str, Any],
    reason: str | None,
    ip: str | None,
) -> None:
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN",
            actor_id=principal.admin_id,
            action=action,
            entity_type=entity,
            entity_id=str(entity_id),
            before_state=before,
            after_state=after,
            reason=reason,
            ip_address=ip,
        ),
    )


async def _rule_set(
    session: AsyncSession, principal: AdminPrincipal, rule_set_id: uuid.UUID, permission: str
) -> PriceRuleSet:
    rs = await session.get(PriceRuleSet, rule_set_id, with_for_update=permission != VIEW)
    if rs is None:
        raise _not_found()
    if not principal.allows(permission, rs.city_id):
        raise _forbidden()
    return rs


def _is_maker(principal: AdminPrincipal, rs: PriceRuleSet) -> bool:
    return principal.admin_id == rs.created_by or principal.admin_id in (rs.editors or [])


def _summary(rs: PriceRuleSet) -> RuleSetSummaryOut:
    return RuleSetSummaryOut(
        id=rs.id,
        city_id=rs.city_id,
        version=rs.version,
        status=rs.status,
        is_placeholder=rs.is_placeholder,
        effective_from=rs.effective_from,
        effective_to=rs.effective_to,
        notes=rs.notes,
        created_by=rs.created_by,
        approved_by=rs.approved_by,
        published_by=rs.published_by,
        published_at=rs.published_at,
        created_at=rs.created_at,
    )


async def _detail(session: AsyncSession, principal: AdminPrincipal, rs: PriceRuleSet) -> RuleSetOut:
    vehicles = {v: k for k, v in (await vehicle_category_ids(session)).items()}
    services = {v: k for k, v in (await service_type_ids(session)).items()}
    rules = await session.scalars(select(PriceRule).where(PriceRule.rule_set_id == rs.id))
    adjustments = await session.scalars(
        select(PriceServiceAdjustment).where(PriceServiceAdjustment.rule_set_id == rs.id)
    )
    fees = await session.scalars(
        select(PriceFeeItem).where(PriceFeeItem.rule_set_id == rs.id).order_by(PriceFeeItem.code)
    )
    return RuleSetOut(
        **_summary(rs).model_dump(),
        editors=list(rs.editors or []),
        approval_reason=rs.approval_reason,
        lock_version=rs.lock_version,
        rules=sorted(
            (
                RuleOut(
                    vehicle_category=vehicles[r.vehicle_category_id],
                    **{f: getattr(r, f) for f in RULE_FIELDS},
                )
                for r in rules
            ),
            key=lambda r: r.vehicle_category,
        ),
        adjustments=sorted(
            (
                AdjustmentOut(
                    service_type=services[a.service_type_id],
                    adjustment_bps=a.adjustment_bps,
                    free_wait_pickup_min=a.free_wait_pickup_min,
                    free_wait_dropoff_min=a.free_wait_dropoff_min,
                )
                for a in adjustments
            ),
            key=lambda a: a.service_type,
        ),
        fee_items=[
            FeeItemOut(
                code=f.code,
                label_en=f.label_en,
                label_am=f.label_am,
                amount_santim=f.amount_santim,
                vehicle_categories=None
                if f.vehicle_category_ids is None
                else sorted(vehicles[i] for i in f.vehicle_category_ids),
                service_types=None
                if f.service_type_ids is None
                else sorted(services[i] for i in f.service_type_ids),
                commission_applicable=f.commission_applicable,
                is_active=f.is_active,
            )
            for f in fees
        ],
        can_publish=rs.status == "DRAFT"
        and principal.allows(APPROVE, rs.city_id)
        and not _is_maker(principal, rs),
    )


def _touch(rs: PriceRuleSet, principal: AdminPrincipal) -> None:
    if principal.admin_id not in (rs.editors or []):
        rs.editors = [*(rs.editors or []), principal.admin_id]
    rs.lock_version += 1


def _codes(
    wanted: list[str] | None, known: dict[str, uuid.UUID], field: str
) -> list[uuid.UUID] | None:
    if wanted is None:
        return None
    unknown = sorted(set(wanted) - set(known))
    if unknown:
        raise errors.validation(field, "unknown", ", ".join(unknown))
    return [known[c] for c in sorted(set(wanted))]


# ------------------------------------------------------------------------------ rule sets
async def list_rule_sets(
    session: AsyncSession, principal: AdminPrincipal, city_id: uuid.UUID | None, production: bool
) -> RuleSetsOut:
    query = select(PriceRuleSet).order_by(PriceRuleSet.city_id, PriceRuleSet.version.desc())
    if city_id is not None:
        query = query.where(PriceRuleSet.city_id == city_id)
    rows = [rs for rs in await session.scalars(query) if principal.allows(VIEW, rs.city_id)]
    return RuleSetsOut(items=[_summary(rs) for rs in rows], production=production)


async def get_rule_set(
    session: AsyncSession, principal: AdminPrincipal, rule_set_id: uuid.UUID
) -> tuple[RuleSetOut, str]:
    rs = await _rule_set(session, principal, rule_set_id, VIEW)
    return await _detail(session, principal, rs), etag(rs)


async def create_draft(
    session: AsyncSession, principal: AdminPrincipal, body: RuleSetCreate, ip: str | None
) -> tuple[RuleSetOut, str]:
    if not principal.allows(EDIT, body.city_id):
        raise _forbidden()
    sets = list(
        await session.scalars(
            select(PriceRuleSet)
            .where(PriceRuleSet.city_id == body.city_id)
            .order_by(PriceRuleSet.version.desc())
            .with_for_update()
        )
    )
    source = next((s for s in sets if s.status == "ACTIVE"), sets[0] if sets else None)
    draft = PriceRuleSet(
        city_id=body.city_id,
        version=(sets[0].version + 1) if sets else 1,
        status="DRAFT",
        notes=body.notes,
        is_placeholder=True,  # DOC-16 §17.1: new values are unapproved until published
        created_by=principal.admin_id,
        editors=[principal.admin_id],
    )
    session.add(draft)
    await session.flush()
    if source is not None:
        for r in await session.scalars(select(PriceRule).where(PriceRule.rule_set_id == source.id)):
            session.add(
                PriceRule(
                    rule_set_id=draft.id,
                    vehicle_category_id=r.vehicle_category_id,
                    **{f: getattr(r, f) for f in RULE_FIELDS},
                )
            )
        for a in await session.scalars(
            select(PriceServiceAdjustment).where(PriceServiceAdjustment.rule_set_id == source.id)
        ):
            session.add(
                PriceServiceAdjustment(
                    rule_set_id=draft.id,
                    service_type_id=a.service_type_id,
                    adjustment_bps=a.adjustment_bps,
                    free_wait_pickup_min=a.free_wait_pickup_min,
                    free_wait_dropoff_min=a.free_wait_dropoff_min,
                )
            )
        for f in await session.scalars(
            select(PriceFeeItem).where(PriceFeeItem.rule_set_id == source.id)
        ):
            session.add(
                PriceFeeItem(
                    rule_set_id=draft.id,
                    code=f.code,
                    label_en=f.label_en,
                    label_am=f.label_am,
                    amount_santim=f.amount_santim,
                    vehicle_category_ids=f.vehicle_category_ids,
                    service_type_ids=f.service_type_ids,
                    commission_applicable=f.commission_applicable,
                    is_active=f.is_active,
                )
            )
    await session.flush()
    await _audit(
        session, principal, "pricing.rule_set_created", "price_rule_set", draft.id, None,
        {"city_id": str(body.city_id), "version": draft.version,
         "copied_from": str(source.id) if source else None},
        None, ip,
    )  # fmt: skip
    await session.commit()
    await session.refresh(draft)
    return await _detail(session, principal, draft), etag(draft)


async def put_rule_set(
    session: AsyncSession,
    principal: AdminPrincipal,
    rule_set_id: uuid.UUID,
    body: RuleSetPut,
    if_match: str | None,
    ip: str | None,
) -> tuple[RuleSetOut, str]:
    rs = await _rule_set(session, principal, rule_set_id, EDIT)
    if rs.status != "DRAFT":
        raise _not_draft()
    _check_if_match(rs, if_match)
    vehicles = await vehicle_category_ids(session)
    services = await service_type_ids(session)
    seen: set[str] = set()
    for i, r in enumerate(body.rules):
        if r.vehicle_category not in vehicles:
            raise errors.validation(f"rules[{i}].vehicle_category", "unknown", "Unknown category.")
        if r.vehicle_category in seen:
            raise errors.validation(f"rules[{i}].vehicle_category", "duplicate", "Listed twice.")
        seen.add(r.vehicle_category)
        if (r.night_start is None) != (r.night_end is None):
            raise errors.validation(f"rules[{i}].night_end", "incomplete", "Give both or neither.")
    seen = set()
    for i, a in enumerate(body.adjustments):
        if a.service_type not in services or a.service_type in seen:
            raise errors.validation(
                f"adjustments[{i}].service_type", "unknown_or_duplicate", a.service_type
            )
        seen.add(a.service_type)
    before = (await _detail(session, principal, rs)).model_dump(
        mode="json", include={"notes", "rules", "adjustments"}
    )
    await session.execute(delete(PriceRule).where(PriceRule.rule_set_id == rs.id))
    await session.execute(
        delete(PriceServiceAdjustment).where(PriceServiceAdjustment.rule_set_id == rs.id)
    )
    for r in body.rules:
        session.add(
            PriceRule(
                rule_set_id=rs.id,
                vehicle_category_id=vehicles[r.vehicle_category],
                **{f: getattr(r, f) for f in RULE_FIELDS},
            )
        )
    for a in body.adjustments:
        session.add(
            PriceServiceAdjustment(
                rule_set_id=rs.id,
                service_type_id=services[a.service_type],
                adjustment_bps=a.adjustment_bps,
                free_wait_pickup_min=a.free_wait_pickup_min,
                free_wait_dropoff_min=a.free_wait_dropoff_min,
            )
        )
    rs.notes = body.notes
    _touch(rs, principal)
    await session.flush()
    await _audit(
        session, principal, "pricing.rule_set_updated", "price_rule_set", rs.id, before,
        body.model_dump(mode="json", exclude={"reason"}), body.reason, ip,
    )  # fmt: skip
    await session.commit()
    await session.refresh(rs)
    return await _detail(session, principal, rs), etag(rs)


async def put_fee_items(
    session: AsyncSession,
    principal: AdminPrincipal,
    rule_set_id: uuid.UUID,
    body: FeeItemsPut,
    if_match: str | None,
    ip: str | None,
) -> tuple[RuleSetOut, str]:
    rs = await _rule_set(session, principal, rule_set_id, EDIT)
    if rs.status != "DRAFT":
        raise _not_draft()
    _check_if_match(rs, if_match)
    vehicles = await vehicle_category_ids(session)
    services = await service_type_ids(session)
    codes = [f.code for f in body.items]
    if len(codes) != len(set(codes)):
        raise errors.validation("items", "duplicate", "Each fee code once.")
    rows = [
        PriceFeeItem(
            rule_set_id=rs.id,
            code=f.code,
            label_en=f.label_en,
            label_am=f.label_am,
            amount_santim=f.amount_santim,
            vehicle_category_ids=_codes(
                f.vehicle_categories, vehicles, f"items[{i}].vehicle_categories"
            ),
            service_type_ids=_codes(f.service_types, services, f"items[{i}].service_types"),
            commission_applicable=f.commission_applicable,
            is_active=f.is_active,
        )
        for i, f in enumerate(body.items)
    ]
    before = (await _detail(session, principal, rs)).model_dump(mode="json", include={"fee_items"})
    await session.execute(delete(PriceFeeItem).where(PriceFeeItem.rule_set_id == rs.id))
    session.add_all(rows)
    _touch(rs, principal)
    await session.flush()
    await _audit(
        session, principal, "pricing.fee_items_updated", "price_rule_set", rs.id, before,
        body.model_dump(mode="json", exclude={"reason"}), body.reason, ip,
    )  # fmt: skip
    await session.commit()
    await session.refresh(rs)
    return await _detail(session, principal, rs), etag(rs)


async def publish(
    session: AsyncSession,
    principal: AdminPrincipal,
    rule_set_id: uuid.UUID,
    body: PublishIn,
    if_match: str | None,
    *,
    production: bool,
    ip: str | None,
    now: dt.datetime | None = None,
) -> tuple[RuleSetOut, str]:
    now = now or dt.datetime.now(dt.UTC)
    rs = await _rule_set(session, principal, rule_set_id, APPROVE)
    if rs.status != "DRAFT":
        raise _not_draft()
    _check_if_match(rs, if_match)
    if _is_maker(principal, rs):
        raise AppError(
            403,
            "MAKER_CHECKER_REQUIRED",
            "Someone who did not prepare this draft must publish it",
        )
    priced = {
        r.vehicle_category_id
        for r in await session.scalars(select(PriceRule).where(PriceRule.rule_set_id == rs.id))
    }
    missing = sorted(
        c.code for c in await quotable_categories(session, rs.city_id) if c.id not in priced
    )
    if missing:
        raise errors.validation(
            "rules", "incomplete", f"No prices for active categories: {', '.join(missing)}"
        )
    placeholder = rs.is_placeholder and not body.approve_prices
    if production and placeholder:
        # DOC-16 §17.2 / ADR-017: never published in production, no switch.
        raise AppError(
            409, "PRICING_NOT_APPROVED", "Placeholder prices cannot be published in production"
        )
    previous = await session.scalar(
        select(PriceRuleSet)
        .where(PriceRuleSet.city_id == rs.city_id, PriceRuleSet.status == "ACTIVE")
        .with_for_update()
    )
    if previous is not None:
        previous.status, previous.effective_to = "RETIRED", now
        await session.flush()  # one ACTIVE set per city (partial unique index)
    if body.approve_prices:
        rs.is_placeholder = False
        rs.approved_by = principal.admin_id
        rs.approval_reason = body.reason
    rs.status, rs.effective_from = "ACTIVE", now
    rs.published_by, rs.published_at = principal.admin_id, now
    rs.lock_version += 1
    await session.flush()
    await _audit(
        session, principal,
        "pricing.prices_approved" if body.approve_prices else "pricing.rule_set_published",
        "price_rule_set", rs.id,
        {"previous_active": str(previous.id) if previous else None},
        {"version": rs.version, "is_placeholder": rs.is_placeholder,
         "effective_from": now.isoformat()},
        body.reason, ip,
    )  # fmt: skip
    await session.commit()
    await session.refresh(rs)
    return await _detail(session, principal, rs), etag(rs)


# ------------------------------------------------------------------------------ commission
def _commission_out(c: CommissionRule, codes: dict[uuid.UUID, str]) -> CommissionOut:
    return CommissionOut(
        id=c.id,
        city_id=c.city_id,
        vehicle_category=None if c.vehicle_category_id is None else codes[c.vehicle_category_id],
        commission_bps=c.commission_bps,
        service_fee_santim=c.service_fee_santim,
        effective_from=c.effective_from,
        effective_to=c.effective_to,
        created_by=c.created_by,
    )


async def list_commissions(
    session: AsyncSession, principal: AdminPrincipal, city_id: uuid.UUID
) -> CommissionsOut:
    if not principal.allows(VIEW, city_id):
        raise _forbidden()
    codes = {v: k for k, v in (await vehicle_category_ids(session)).items()}
    rows = await session.scalars(
        select(CommissionRule)
        .where(CommissionRule.city_id == city_id)
        .order_by(CommissionRule.effective_from.desc())
    )
    return CommissionsOut(items=[_commission_out(c, codes) for c in rows])


async def add_commission(
    session: AsyncSession,
    principal: AdminPrincipal,
    city_id: uuid.UUID,
    body: CommissionIn,
    ip: str | None,
    now: dt.datetime | None = None,
) -> CommissionOut:
    """A new version from now on; the one it replaces ends now (FR-ADM-PRC-02)."""
    now = now or dt.datetime.now(dt.UTC)
    if not principal.allows(APPROVE, city_id):
        raise _forbidden()
    vehicles = await vehicle_category_ids(session)
    category_id = None
    if body.vehicle_category is not None:
        category_id = vehicles.get(body.vehicle_category)
        if category_id is None:
            raise errors.validation("vehicle_category", "unknown", "Unknown category.")
    current = list(
        await session.scalars(
            select(CommissionRule)
            .where(
                CommissionRule.city_id == city_id,
                CommissionRule.vehicle_category_id.is_(None)
                if category_id is None
                else CommissionRule.vehicle_category_id == category_id,
                CommissionRule.effective_from <= now,
                func.coalesce(CommissionRule.effective_to, now + dt.timedelta(seconds=1)) > now,
            )
            .with_for_update()
        )
    )
    for c in current:
        c.effective_to = now
    rule = CommissionRule(
        city_id=city_id,
        vehicle_category_id=category_id,
        commission_bps=body.commission_bps,
        service_fee_santim=body.service_fee_santim,
        effective_from=now,
        created_by=principal.admin_id,
        approved_by=principal.admin_id,
    )
    session.add(rule)
    await session.flush()
    await _audit(
        session, principal, "pricing.commission_changed", "commission_rule", rule.id,
        {"replaced": [str(c.id) for c in current],
         "commission_bps": [c.commission_bps for c in current]},
        body.model_dump(mode="json", exclude={"reason"}), body.reason, ip,
    )  # fmt: skip
    await session.commit()
    await session.refresh(rule)
    return _commission_out(rule, {v: k for k, v in vehicles.items()})


# ------------------------------------------------------------------------------ simulator
async def simulate(
    session: AsyncSession,
    principal: AdminPrincipal,
    body: SimulateIn,
    now: dt.datetime | None = None,
) -> SimulationOut:
    """API-264 (FR-ADM-PRC-06): the customer quote path, nothing stored (DOC-16 §16.4)."""
    now = now or dt.datetime.now(dt.UTC)
    prep = await prepare(session, body)
    if not principal.allows(VIEW, prep.city_id):
        raise _forbidden()
    active = await active_rule_set(session, prep.city_id)
    draft = None
    if body.rule_set_id is not None:
        draft = await _rule_set(session, principal, body.rule_set_id, VIEW)
        if draft.city_id != prep.city_id:
            raise errors.validation("rule_set_id", "other_city", "That set is for another city.")
    active_eval = None if active is None else await evaluate(session, body, prep, active, now)
    draft_eval = None if draft is None else await evaluate(session, body, prep, draft, now)
    route = active_eval or draft_eval
    if route is None:
        raise errors.pricing_not_approved()
    return SimulationOut(
        route=route.route_out(),
        active=None if active_eval is None else active_eval.options,
        active_version=None if active is None else active.version,
        draft=None if draft_eval is None else draft_eval.options,
        draft_version=None if draft is None else draft.version,
    )


# ------------------------------------------------------------------------------ reference
async def reference(
    session: AsyncSession, principal: AdminPrincipal, city_id: uuid.UUID
) -> PricingReferenceOut:
    """Codes and names the pricing screens need, readable with ``pricing.view`` alone."""
    if not principal.allows(VIEW, city_id):
        raise _forbidden()
    active = {c.code: c for c in await quotable_categories(session, city_id)}
    return PricingReferenceOut(
        vehicle_categories=[
            ReferenceCategoryOut(
                code=code,
                name_en=active[code].name_en if code in active else None,
                active_in_city=code in active,
                max_helpers=active[code].max_helpers if code in active else None,
            )
            for code in sorted(await vehicle_category_ids(session))
        ],
        service_types=[
            ReferenceServiceOut(
                code=s.code,
                name_en=s.name_en,
                offers_helpers=s.offers_helpers,
                size_presets=s.size_presets,
                active_in_city=s.is_active and s.cities.get(city_id, False),
            )
            for s in (await list_service_types(session)).items
        ],
        cargo_categories=[
            ReferenceCargoOut(id=c.id, code=c.code, name_en=c.name_en)
            for c in (await list_cargo(session)).items
            if c.is_active and not c.is_prohibited
        ],
    )
