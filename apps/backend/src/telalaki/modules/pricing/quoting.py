"""Quotes (API-037, FR-CUS-10, DOC-16): one priced option per suitable vehicle category.

Order of checks: profile, promo, service area, service type, items, then prices. The
placeholder guard (ADR-017, DOC-16 §17) runs before anything is priced and has no switch:
in production a placeholder or missing rule set means ``PRICING_NOT_APPROVED`` (503).
"""

import datetime as dt
import uuid
import zoneinfo
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.ids import uuid7
from telalaki.integrations.routes import Point, Route, estimated_route
from telalaki.modules.catalog.api import (
    BookableCargo,
    QuotableServiceType,
    bookable_cargo,
    city_timezone,
    decimal_setting,
    quotable_service_type,
    service_area_at,
    size_preset,
)
from telalaki.modules.customers.api import customer_profile_state, ensure_can_book
from telalaki.modules.fleet.api import (
    Handling,
    Item,
    LoadingHelp,
    QuotableCategory,
    evaluate_fit,
    quotable_categories,
)
from telalaki.modules.pricing import errors
from telalaki.modules.pricing.engine import (
    Fare,
    FareInput,
    FeeItem,
    PriceRule,
    calculate,
    in_night_window,
)
from telalaki.modules.pricing.models import (
    CommissionRule,
    PriceFeeItem,
    PriceRuleSet,
    PriceServiceAdjustment,
    Quote,
)
from telalaki.modules.pricing.models import (
    PriceRule as PriceRuleRow,
)
from telalaki.modules.pricing.schemas import (
    AddressIn,
    CategoryRefOut,
    ItemIn,
    LineOut,
    MoneyOut,
    OptionOut,
    QuoteIn,
    QuotesOut,
    RouteOut,
)

QUOTE_TTL = dt.timedelta(minutes=10)  # FR-CUS-10
FILL_FACTOR_KEY = "fit.volume_fill_factor"
# Reasons beyond the fit rules F1-F7 (CHANGELOG 1.2.16).
HELPERS_EXCEED_MAX = "HELPERS_EXCEED_MAX"
NOT_PRICED = "NOT_PRICED"

FLAGS = (
    ("fragile", Handling.FRAGILE),
    ("keep_upright", Handling.KEEP_UPRIGHT),
    ("keep_dry", Handling.KEEP_DRY),
    ("two_person_lift", Handling.TWO_PERSON_LIFT),
)


def guard_rule_set(rule_set: PriceRuleSet | None, *, production: bool) -> PriceRuleSet:
    """ADR-017: no quote without an active rule set; in production, none from a placeholder."""
    if rule_set is None or (production and rule_set.is_placeholder):
        raise errors.pricing_not_approved()
    return rule_set


@dataclass(frozen=True)
class _Line:
    item: Item
    surcharge_bps: int
    snapshot: dict[str, Any]


def _items(body: QuoteIn, cargo: dict[uuid.UUID, BookableCargo]) -> list[_Line]:
    lines = []
    for i, it in enumerate(body.items):
        field = f"items[{i}]"
        category = cargo.get(it.cargo_category_id)
        if category is None:
            raise errors.validation(
                f"{field}.cargo_category_id", "not_bookable", "This kind of goods cannot be sent."
            )
        dims = _dimensions(it, category, field)
        flags = frozenset(flag for name, flag in FLAGS if getattr(it, name))
        lines.append(
            _Line(
                Item(category.code, it.quantity, it.weight_per_piece_g, *dims, flags),
                category.surcharge_bps,
                {
                    "line_no": i + 1,
                    "cargo_category_id": str(category.id),
                    "cargo_category": category.code,
                    "description": it.description,
                    "quantity": it.quantity,
                    "weight_per_piece_g": it.weight_per_piece_g,
                    "dimensions_cm": list(dims),
                    "size_preset": it.size_preset,
                    "handling": sorted(flags),
                },
            )
        )
    return lines


def _dimensions(it: ItemIn, category: BookableCargo, field: str) -> tuple[int, int, int]:
    if it.size_preset is None:
        assert it.length_cm  # the schema guarantees all three
        assert it.width_cm
        assert it.height_cm
        return it.length_cm, it.width_cm, it.height_cm
    if category.requires_dimensions:
        raise errors.validation(
            f"{field}.size_preset", "dimensions_required", "Measure this item instead."
        )
    preset = size_preset(it.size_preset)
    if preset is None:
        raise errors.validation(f"{field}.size_preset", "unknown", "Unknown size.")
    length, width, height, max_weight_g = preset
    if it.weight_per_piece_g > max_weight_g:
        raise errors.validation(
            f"{field}.weight_per_piece_g", "too_heavy_for_size", "Too heavy for this size."
        )
    return length, width, height


async def _city_of(session: AsyncSession, pickup: AddressIn, dropoff: AddressIn) -> uuid.UUID:
    start = await service_area_at(session, pickup.lat, pickup.lng)
    if not start.inside or start.city_id is None:
        raise errors.outside_service_area("pickup")
    end = await service_area_at(session, dropoff.lat, dropoff.lng)
    if not end.inside or end.city_id != start.city_id:
        raise errors.outside_service_area("dropoff")
    return start.city_id


async def _commission(
    session: AsyncSession, city_id: uuid.UUID, now: dt.datetime
) -> list[CommissionRule]:
    """Rules in force for the city, category-specific first, newest first."""
    rows = await session.scalars(
        select(CommissionRule)
        .where(
            CommissionRule.city_id == city_id,
            CommissionRule.effective_from <= now,
            or_(CommissionRule.effective_to.is_(None), CommissionRule.effective_to > now),
        )
        .order_by(
            CommissionRule.vehicle_category_id.is_(None),
            CommissionRule.effective_from.desc(),
        )
    )
    return list(rows)


def _commission_for(rules: list[CommissionRule], category_id: uuid.UUID) -> CommissionRule | None:
    for r in rules:
        if r.vehicle_category_id in (category_id, None):
            return r
    return None


def _engine_rule(row: PriceRuleRow) -> PriceRule:
    return PriceRule(
        base_fare=row.base_fare_santim,
        per_km=row.per_km_santim,
        minimum_fare=row.minimum_fare_santim,
        included_km=row.included_km,
        per_minute=row.per_minute_santim,
        included_weight_kg=row.included_weight_kg,
        per_extra_kg=row.per_extra_kg_santim,
        oversize_threshold_cm=row.oversize_threshold_cm,
        oversize_item_fee=row.oversize_item_fee_santim,
        handling_fees={k: int(v) for k, v in row.handling_fees.items()},
        helper_fee=row.helper_fee_santim,
        floor_fee=row.floor_fee_santim,
        night_surcharge_bps=row.night_surcharge_bps,
        waiting_per_minute=row.waiting_per_minute_santim,
    )


def _fees_for(
    fees: list[PriceFeeItem], category_id: uuid.UUID, service_type_id: uuid.UUID
) -> list[PriceFeeItem]:
    return [
        f
        for f in fees
        if (f.vehicle_category_ids is None or category_id in f.vehicle_category_ids)
        and (f.service_type_ids is None or service_type_id in f.service_type_ids)
    ]


def _label(code: str, ctx: dict[str, Any]) -> str:
    if code.startswith("FEE:"):
        return str(ctx["fee_labels"].get(code[4:], code[4:]))
    match code:
        case "DISTANCE":
            return f"Distance ({ctx['km']} km)"
        case "HELPERS":
            return f"{ctx['helpers']} helper(s)"
        case "FLOOR_CARRY":
            return f"{ctx['floors']} floor(s) without lift"
    return {
        "BASE_FARE": "Base fare",
        "TIME": "Time",
        "WEIGHT_SURCHARGE": "Extra weight",
        "SIZE_SURCHARGE": "Large items",
        "SERVICE_ADJUSTMENT": "Service adjustment",
        "CARGO_SURCHARGE": "Cargo surcharge",
        "NIGHT_SURCHARGE": "Night surcharge",
        "MINIMUM_FARE_ADJUSTMENT": "Minimum fare",
        "HANDLING": "Handling",
        "SERVICE_FEE": "Service fee",
        "PROMO": "Promotion",
        "ROUNDING": "Rounding",
    }.get(code, code)


def _point(a: AddressIn) -> Any:
    return func.ST_GeogFromText(f"SRID=4326;POINT({a.lng!r} {a.lat!r})")


def _address(a: AddressIn) -> dict[str, Any]:
    return {
        "address_text": a.address_text,
        "landmark_note": a.landmark_note,
        "google_place_id": a.google_place_id,
    }


def _ref(c: QuotableCategory) -> CategoryRefOut:
    return CategoryRefOut(id=c.id, code=c.code, name_en=c.name_en, name_am=c.name_am)


@dataclass(frozen=True)
class Prepared:
    """A validated request: where, which service and which goods."""

    city_id: uuid.UUID
    service: QuotableServiceType
    lines: list[_Line]

    @property
    def items(self) -> list[Item]:
        return [line.item for line in self.lines]


@dataclass(frozen=True)
class Priced:
    category: QuotableCategory
    fare: Fare
    commission: CommissionRule
    adjustment: PriceServiceAdjustment | None
    fill_factor: Decimal


@dataclass
class Evaluation:
    route: Route
    options: list[OptionOut]
    priced: dict[uuid.UUID, Priced]  # by vehicle category id

    def route_out(self) -> RouteOut:
        return RouteOut(
            distance_m=self.route.distance_m,
            duration_s=self.route.duration_s,
            polyline=self.route.polyline,
            distance_source=self.route.source.value,
        )


async def prepare(session: AsyncSession, body: QuoteIn) -> Prepared:
    """Service area, service type and items; the same checks for customers and the simulator."""
    city_id = await _city_of(session, body.pickup, body.dropoff)
    service = await quotable_service_type(session, city_id, body.service_type)
    if service is None:
        raise errors.service_type_not_available()
    if body.helpers_count and not service.offers_helpers:
        raise errors.validation(
            "helpers_count", "not_offered", "Loading help is not offered for this service."
        )
    return Prepared(city_id, service, _items(body, await bookable_cargo(session)))


async def active_rule_set(session: AsyncSession, city_id: uuid.UUID) -> PriceRuleSet | None:
    return await session.scalar(
        select(PriceRuleSet).where(PriceRuleSet.city_id == city_id, PriceRuleSet.status == "ACTIVE")
    )


async def evaluate(
    session: AsyncSession,
    body: QuoteIn,
    prep: Prepared,
    rule_set: PriceRuleSet,
    now: dt.datetime,
) -> Evaluation:
    """Fit and fare of every active category under ``rule_set``. Reads only; no quote ids."""
    rules = {
        r.vehicle_category_id: r
        for r in await session.scalars(
            select(PriceRuleRow).where(PriceRuleRow.rule_set_id == rule_set.id)
        )
    }
    adjustment = await session.get(PriceServiceAdjustment, (rule_set.id, prep.service.id))
    fees = list(
        await session.scalars(
            select(PriceFeeItem)
            .where(PriceFeeItem.rule_set_id == rule_set.id, PriceFeeItem.is_active)
            .order_by(PriceFeeItem.code)
        )
    )
    commissions = await _commission(session, prep.city_id, now)
    try:
        fill_factor = await decimal_setting(session, FILL_FACTOR_KEY)
    except LookupError as exc:
        raise errors.service_unavailable() from exc
    local = now.astimezone(zoneinfo.ZoneInfo(await city_timezone(session, prep.city_id))).time()

    categories = await quotable_categories(session, prep.city_id)
    if body.vehicle_category_ids is not None:
        wanted = set(body.vehicle_category_ids)
        if wanted - {c.id for c in categories}:
            raise errors.validation(
                "vehicle_category_ids", "not_available", "Some vehicle types are not available."
            )
        categories = [c for c in categories if c.id in wanted]

    route = estimated_route(
        Point(body.pickup.lat, body.pickup.lng), Point(body.dropoff.lat, body.dropoff.lng)
    )
    floors = body.floors.pickup + body.floors.dropoff
    ctx = {
        "km": f"{route.distance_km:.1f}",
        "helpers": body.helpers_count,
        "floors": floors,
        "fee_labels": {f.code: f.label_en for f in fees},
    }
    result = Evaluation(route, [], {})
    for category in categories:
        reasons = [
            str(r)
            for r in evaluate_fit(
                prep.items, category.capacity, LoadingHelp(helpers=body.helpers_count), fill_factor
            ).reasons
        ]
        if body.helpers_count > category.max_helpers:
            reasons.append(HELPERS_EXCEED_MAX)
        row = rules.get(category.id)
        commission = _commission_for(commissions, category.id)
        if row is None or commission is None:
            reasons.append(NOT_PRICED)
        if reasons:
            result.options.append(
                OptionOut(
                    vehicle_category=_ref(category), suitable=False, unsuitable_reasons=reasons
                )
            )
            continue
        assert row is not None
        assert commission is not None
        applicable = _fees_for(fees, category.id, prep.service.id)
        fare = calculate(
            _engine_rule(row),
            FareInput(
                distance_km=route.distance_km,
                items=prep.items,
                cargo_surcharge_bps={ln.item.cargo_category: ln.surcharge_bps for ln in prep.lines},
                duration_min=route.duration_min,
                service_adjustment_bps=adjustment.adjustment_bps if adjustment else 0,
                helpers=body.helpers_count,
                floors_without_lift=floors,
                at_night=_at_night(row, local),
                fees=[
                    FeeItem(f.code, f.amount_santim, f.commission_applicable) for f in applicable
                ],
                service_fee=commission.service_fee_santim,
                commission_bps=commission.commission_bps,
                rounding_santim=row.rounding_santim,
            ),
        )
        result.priced[category.id] = Priced(category, fare, commission, adjustment, fill_factor)
        result.options.append(
            OptionOut(
                vehicle_category=_ref(category),
                suitable=True,
                breakdown=[
                    LineOut(
                        code=ln.code, label=_label(ln.code, ctx), amount=MoneyOut(amount=ln.amount)
                    )
                    for ln in fare.lines
                ],
                total=MoneyOut(amount=fare.total),
            )
        )
    priced = [o for o in result.options if o.suitable and o.total is not None]
    if priced:
        min(priced, key=lambda o: o.total.amount if o.total else 0).recommended = True
    return result


async def create_quotes(
    session: AsyncSession,
    customer_id: uuid.UUID,
    body: QuoteIn,
    *,
    production: bool,
    now: dt.datetime | None = None,
) -> QuotesOut:
    now = now or dt.datetime.now(dt.UTC)
    state = await customer_profile_state(session, customer_id)
    if state.profile_status != "COMPLETE":
        raise errors.profile_required()
    await ensure_can_book(session, customer_id)
    if body.promo_code is not None:
        # Promotions (DOC-16 §6) are not implemented yet: refuse rather than ignore the code.
        raise errors.promo_invalid("Promo codes are not available yet.")
    prep = await prepare(session, body)
    rule_set = guard_rule_set(await active_rule_set(session, prep.city_id), production=production)
    result = await evaluate(session, body, prep, rule_set, now)
    if not result.priced:
        raise errors.no_suitable_vehicle(
            [
                {"vehicle_category": o.vehicle_category.code, "reasons": o.unsuitable_reasons}
                for o in result.options
            ]
        )
    expires_at = now + QUOTE_TTL
    for option in result.options:
        p = result.priced.get(option.vehicle_category.id)
        if p is None:
            continue
        quote = _quote(customer_id, prep, rule_set, p, body, result.route, expires_at)
        session.add(quote)
        option.quote_id, option.expires_at = quote.id, expires_at
    await session.commit()
    return QuotesOut(
        route=result.route_out(),
        options=result.options,
        pricing_status="PLACEHOLDER" if rule_set.is_placeholder else "APPROVED",
    )


def _at_night(row: PriceRuleRow, local: dt.time) -> bool:
    return in_night_window(local, row.night_start, row.night_end)


def _quote(
    customer_id: uuid.UUID,
    prep: Prepared,
    rule_set: PriceRuleSet,
    p: Priced,
    body: QuoteIn,
    route: Route,
    expires_at: dt.datetime,
) -> Quote:
    fare, commission, adjustment, lines = p.fare, p.commission, p.adjustment, prep.lines
    return Quote(
        id=uuid7(),
        customer_id=customer_id,
        city_id=prep.city_id,
        vehicle_category_id=p.category.id,
        rule_set_id=rule_set.id,
        commission_rule_id=commission.id,
        pickup_location=_point(body.pickup),
        dropoff_location=_point(body.dropoff),
        pickup_address=_address(body.pickup),
        dropoff_address=_address(body.dropoff),
        route_distance_m=route.distance_m,
        route_duration_s=route.duration_s,
        route_polyline=route.polyline,
        distance_source=route.source.value,
        service_type_id=prep.service.id,
        items=[line.snapshot for line in lines],
        total_weight_g=sum(i.item.weight_g * i.item.quantity for i in lines),
        total_pieces=sum(i.item.quantity for i in lines),
        helpers_count=body.helpers_count,
        floors_pickup=body.floors.pickup,
        floors_dropoff=body.floors.dropoff,
        fill_factor=p.fill_factor,
        breakdown={
            "lines": [{"code": ln.code, "amount": ln.amount} for ln in fare.lines],
            "transport_fare": fare.transport_fare,
            "fare": fare.fare,
            "rounding": fare.rounding,
            "commission_bps": commission.commission_bps,
            "commission": fare.commission,
            "driver_earning": fare.driver_earning,
            "platform_revenue": fare.platform_revenue,
            "rule_set_version": rule_set.version,
            "is_placeholder": rule_set.is_placeholder,
            "free_wait_min": {
                "pickup": adjustment.free_wait_pickup_min if adjustment else 0,
                "dropoff": adjustment.free_wait_dropoff_min if adjustment else 0,
            },
        },
        subtotal_santim=fare.fare,
        discount_santim=fare.discount,
        service_fee_santim=fare.service_fee,
        total_santim=fare.total,
        expires_at=expires_at,
    )
