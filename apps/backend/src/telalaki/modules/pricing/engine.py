"""Fare engine (DOC-16 §3, §5, §6, §13): pure functions, no I/O.

All money is integer santim (1 ETB = 100 santim). Every line is rounded half-up on its own;
the total is rounded to ``rounding_santim`` and the difference goes to a ``ROUNDING`` line so
the breakdown always sums exactly to the total. Rounding never changes the driver's earning.
"""

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from telalaki.modules.fleet.api import Item


def half_up(value: Decimal) -> int:
    """Nearest integer santim, halves away from zero."""
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def bps(amount: int, basis_points: int) -> int:
    return half_up(Decimal(amount) * basis_points / 10_000)


@dataclass(frozen=True)
class PriceRule:
    """One vehicle category's row of a versioned rule set (``price_rules``)."""

    base_fare: int
    per_km: int
    minimum_fare: int
    included_km: Decimal = Decimal(0)
    per_minute: int = 0
    included_weight_kg: int = 0
    per_extra_kg: int = 0
    oversize_threshold_cm: int | None = None
    oversize_item_fee: int = 0
    handling_fees: Mapping[str, int] = field(default_factory=dict)  # per handling flag
    helper_fee: int = 0
    floor_fee: int = 0
    night_surcharge_bps: int = 0
    waiting_per_minute: int = 0


@dataclass(frozen=True)
class FeeItem:
    """An applicable approved fee (``price_fee_items``)."""

    code: str
    amount: int
    commission_applicable: bool


@dataclass(frozen=True)
class FareInput:
    distance_km: Decimal
    items: Sequence[Item]
    cargo_surcharge_bps: Mapping[str, int]  # cargo category -> surcharge
    duration_min: Decimal = Decimal(0)
    service_adjustment_bps: int = 0  # may be negative
    helpers: int = 0
    floors_without_lift: int = 0
    at_night: bool = False
    fees: Sequence[FeeItem] = ()
    service_fee: int = 0
    commission_bps: int = 0
    discount: int = 0  # promotion P, already limited by promo_discount
    rounding_santim: int = 100


@dataclass(frozen=True)
class Line:
    code: str
    amount: int


@dataclass(frozen=True)
class Fare:
    lines: tuple[Line, ...]
    transport_fare: int
    fare: int  # F, the quoted fare
    service_fee: int  # S
    discount: int  # P
    total: int  # T, what the customer pays
    rounding: int
    commission: int  # K
    driver_earning: int  # E = F - K
    platform_revenue: int  # K + S + rounding

    def line(self, code: str) -> int:
        return sum(item.amount for item in self.lines if item.code == code)


def promo_discount(kind: str, value: int, max_discount: int | None, fare: int) -> int:
    """§6: PERCENT value in basis points capped by ``max_discount``; FIXED in santim."""
    if kind == "PERCENT":
        discount = bps(fare, value)
        if max_discount is not None:
            discount = min(discount, max_discount)
    elif kind == "FIXED":
        discount = value
    else:
        raise ValueError(f"unknown promotion kind {kind}")
    return max(0, min(discount, fare))


def in_night_window(local: dt.time, start: dt.time | None, end: dt.time | None) -> bool:
    """Night window in local time; a window may wrap past midnight (22:00-06:00)."""
    if start is None or end is None or start == end:
        return False
    if start < end:
        return start <= local < end
    return local >= start or local < end


def waiting_fee(wait_min: int, free_min: int, per_minute: int, cap_min: int = 60) -> int:
    """§5 per stop: minutes beyond the free time, capped."""
    return min(max(0, wait_min - free_min), cap_min) * per_minute


def calculate(rule: PriceRule, inp: FareInput) -> Fare:
    """§3 quoted fare, total, commission and driver earning."""
    if (
        inp.distance_km < 0
        or inp.duration_min < 0
        or inp.helpers < 0
        or inp.floors_without_lift < 0
    ):
        raise ValueError("negative input")
    if not inp.items:
        raise ValueError("at least one item line is required")
    if inp.rounding_santim < 1:
        raise ValueError("rounding_santim must be >= 1")
    lines: list[Line] = []

    def add(code: str, amount: int) -> int:
        if amount:
            lines.append(Line(code, amount))
        return amount

    base = add("BASE_FARE", rule.base_fare)
    distance = add(
        "DISTANCE", half_up(max(Decimal(0), inp.distance_km - rule.included_km) * rule.per_km)
    )
    time_fare = add("TIME", half_up(inp.duration_min * rule.per_minute))
    trip_raw = base + distance + time_fare

    weight_g = sum(i.weight_g * i.quantity for i in inp.items)
    extra_kg = max(Decimal(0), Decimal(weight_g) / 1000 - rule.included_weight_kg)
    weight = add("WEIGHT_SURCHARGE", half_up(extra_kg * rule.per_extra_kg))
    threshold = rule.oversize_threshold_cm
    oversize = 0
    if threshold is not None:
        oversize = sum(
            i.quantity for i in inp.items if max(i.length_cm, i.width_cm, i.height_cm) > threshold
        )
    size = add("SIZE_SURCHARGE", oversize * rule.oversize_item_fee)
    service = add("SERVICE_ADJUSTMENT", bps(trip_raw, inp.service_adjustment_bps))
    surcharge = max(
        (inp.cargo_surcharge_bps.get(i.cargo_category, 0) for i in inp.items), default=0
    )
    cargo = add("CARGO_SURCHARGE", bps(trip_raw, surcharge))
    night = add("NIGHT_SURCHARGE", bps(trip_raw, rule.night_surcharge_bps) if inp.at_night else 0)
    subtotal = trip_raw + weight + size + service + cargo + night
    add("MINIMUM_FARE_ADJUSTMENT", max(0, rule.minimum_fare - subtotal))
    transport = max(rule.minimum_fare, subtotal)

    flags = {flag for i in inp.items for flag in i.handling}
    handling = add("HANDLING", sum(rule.handling_fees.get(flag, 0) for flag in sorted(flags)))
    helpers = add("HELPERS", inp.helpers * rule.helper_fee)
    floors = add("FLOOR_CARRY", inp.floors_without_lift * rule.floor_fee)
    fees = sum(add(f"FEE:{f.code}", f.amount) for f in inp.fees)
    fare = transport + handling + helpers + floors + fees

    service_fee = add("SERVICE_FEE", inp.service_fee)
    if not 0 <= inp.discount <= fare:
        raise ValueError("discount must be between 0 and the fare")
    add("PROMO", -inp.discount)
    before = fare + service_fee - inp.discount
    step = inp.rounding_santim
    total = half_up(Decimal(before) / step) * step
    rounding = add("ROUNDING", total - before)

    # D-09: labour fees (helpers, floor carry) are not commissioned; promos never reduce it.
    commission_base = (
        transport + handling + sum(f.amount for f in inp.fees if f.commission_applicable)
    )
    commission = bps(commission_base, inp.commission_bps)
    return Fare(
        lines=tuple(lines),
        transport_fare=transport,
        fare=fare,
        service_fee=service_fee,
        discount=inp.discount,
        total=total,
        rounding=rounding,
        commission=commission,
        driver_earning=fare - commission,
        platform_revenue=commission + service_fee + rounding,
    )
