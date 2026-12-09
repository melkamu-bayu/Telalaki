"""Fare engine (DOC-16 §14 worked examples and §16 acceptance criteria 1)."""

import datetime as dt
import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from telalaki.modules.fleet.fit import Handling, Item
from telalaki.modules.pricing.engine import (
    FareInput,
    FeeItem,
    PriceRule,
    calculate,
    half_up,
    in_night_window,
    promo_discount,
    waiting_fee,
)

# DOC-16 §15 placeholder rows (santim) - test data only, no commercial meaning.
MOTORCYCLE = PriceRule(
    base_fare=6_000, per_km=1_200, minimum_fare=8_000, included_weight_kg=5, per_extra_kg=200,
    handling_fees={"FRAGILE": 2_000, "KEEP_UPRIGHT": 0}, waiting_per_minute=200,
)  # fmt: skip
PICKUP = PriceRule(
    base_fare=30_000, per_km=3_500, minimum_fare=40_000, included_weight_kg=400, per_extra_kg=50,
    oversize_threshold_cm=150, oversize_item_fee=7_500,
    handling_fees={"FRAGILE": 2_000, "KEEP_UPRIGHT": 5_000}, helper_fee=15_000, floor_fee=5_000,
    waiting_per_minute=500,
)  # fmt: skip
SURCHARGES = {"FURNITURE": 500, "LARGE_APPLIANCE": 500, "CONSTRUCTION_MATERIALS": 1_000}
UP, LIFT = Handling.KEEP_UPRIGHT, Handling.TWO_PERSON_LIFT


def test_example_a_express_document_by_motorcycle() -> None:
    envelope = Item("DOCUMENTS", 1, 300, 35, 25, 2)
    fare = calculate(
        MOTORCYCLE,
        FareInput(Decimal("6.2"), [envelope], SURCHARGES, commission_bps=1_500),
    )
    assert [(line.code, line.amount) for line in fare.lines] == [
        ("BASE_FARE", 6_000),
        ("DISTANCE", 7_440),
        ("ROUNDING", -40),
    ]
    assert fare.transport_fare == 13_440
    assert fare.fare == 13_440
    assert fare.total == 13_400
    assert fare.commission == 2_016
    assert fare.driver_earning == 11_424
    assert fare.platform_revenue == 1_976
    assert fare.total + fare.discount == fare.driver_earning + fare.platform_revenue


def test_example_b_furniture_by_pickup_with_helpers() -> None:
    sofa = Item("FURNITURE", 1, 60_000, 180, 85, 80, frozenset({LIFT}))
    fridge = Item("LARGE_APPLIANCE", 1, 70_000, 70, 70, 170, frozenset({UP, LIFT}))
    fare = calculate(
        PICKUP,
        FareInput(
            Decimal("9.45"),
            [sofa, fridge],
            SURCHARGES,
            helpers=2,
            floors_without_lift=3,
            commission_bps=1_500,
            discount=promo_discount("FIXED", 5_000, None, 131_229),
        ),
    )
    assert dict((line.code, line.amount) for line in fare.lines) == {
        "BASE_FARE": 30_000,
        "DISTANCE": 33_075,
        "SIZE_SURCHARGE": 15_000,
        "CARGO_SURCHARGE": 3_154,
        "HANDLING": 5_000,
        "HELPERS": 30_000,
        "FLOOR_CARRY": 15_000,
        "PROMO": -5_000,
        "ROUNDING": -29,
    }
    assert fare.transport_fare == 81_229
    assert fare.fare == 131_229
    assert fare.total == 126_200
    assert fare.commission == 12_934
    assert fare.driver_earning == 118_295
    assert fare.platform_revenue == 12_905
    assert fare.total + fare.discount == fare.driver_earning + fare.platform_revenue


def test_minimum_fare_line_and_night_and_service_adjustment() -> None:
    small = Item("DOCUMENTS", 1, 100, 10, 10, 1)
    fare = calculate(MOTORCYCLE, FareInput(Decimal("0.5"), [small], {}))
    assert fare.line("MINIMUM_FARE_ADJUSTMENT") == 8_000 - 6_600
    assert fare.transport_fare == 8_000
    night = PriceRule(**{**MOTORCYCLE.__dict__, "night_surcharge_bps": 2_000})
    fare = calculate(
        night, FareInput(Decimal(10), [small], {}, at_night=True, service_adjustment_bps=-1_000)
    )
    assert fare.line("NIGHT_SURCHARGE") == 3_600  # 18,000 x 20 %
    assert fare.line("SERVICE_ADJUSTMENT") == -1_800


def test_labour_fees_and_flagged_fees_in_commission() -> None:
    box = Item("GENERAL", 1, 1_000, 30, 30, 30)
    fees = [FeeItem("PARKING", 1_000, False), FeeItem("BRIDGE", 2_000, True)]
    fare = calculate(
        PICKUP, FareInput(Decimal(1), [box], {}, helpers=1, fees=fees, commission_bps=1_000)
    )
    assert fare.line("FEE:PARKING") == 1_000
    # commission base = transport 40,000 (minimum) + BRIDGE 2,000
    assert fare.commission == 4_200


def test_promotions_and_helpers() -> None:
    assert promo_discount("PERCENT", 1_000, 2_000, 50_000) == 2_000  # 10 % capped at 20 ETB
    assert promo_discount("PERCENT", 1_000, None, 12_345) == 1_235
    assert promo_discount("FIXED", 99_999, None, 10_000) == 10_000
    with pytest.raises(ValueError, match="unknown"):
        promo_discount("BOGO", 1, None, 1)
    assert waiting_fee(20, 5, 300) == 4_500
    assert waiting_fee(200, 5, 300) == 18_000  # capped at 60 min
    assert waiting_fee(3, 5, 300) == 0
    assert in_night_window(dt.time(23), dt.time(22), dt.time(6))
    assert in_night_window(dt.time(5, 59), dt.time(22), dt.time(6))
    assert not in_night_window(dt.time(6), dt.time(22), dt.time(6))
    assert not in_night_window(dt.time(23), None, None)
    assert half_up(Decimal("-0.5")) == -1


def test_invalid_input() -> None:
    item = Item("GENERAL", 1, 1, 1, 1, 1)
    with pytest.raises(ValueError, match="discount"):
        calculate(PICKUP, FareInput(Decimal(1), [item], {}, discount=10**9))
    with pytest.raises(ValueError, match="negative"):
        calculate(PICKUP, FareInput(Decimal(-1), [item], {}))
    with pytest.raises(ValueError, match="item"):
        calculate(PICKUP, FareInput(Decimal(1), [], {}))


items_st = st.lists(
    st.builds(
        Item,
        cargo_category=st.sampled_from(["GENERAL", "FURNITURE", "CONSTRUCTION_MATERIALS"]),
        quantity=st.integers(1, 10),
        weight_g=st.integers(0, 500_000),
        length_cm=st.integers(1, 400),
        width_cm=st.integers(1, 200),
        height_cm=st.integers(1, 200),
        handling=st.frozensets(st.sampled_from(list(Handling))),
    ),
    min_size=1,
    max_size=20,
)


@settings(max_examples=2_000, deadline=None)
@given(
    items=items_st,
    km=st.decimals(0, 300, places=2),
    minutes=st.decimals(0, 600, places=1),
    per_minute=st.integers(0, 500),
    adjustment=st.integers(-3_000, 3_000),
    helpers=st.integers(0, 6),
    floors=st.integers(0, 20),
    night=st.booleans(),
    service_fee=st.integers(0, 5_000),
    commission=st.integers(0, 3_000),
    promo=st.integers(0, 100),
    rounding=st.sampled_from([1, 5, 50, 100]),
)
def test_breakdown_always_sums_to_total(
    items: list[Item],
    km: Decimal,
    minutes: Decimal,
    per_minute: int,
    adjustment: int,
    helpers: int,
    floors: int,
    night: bool,
    service_fee: int,
    commission: int,
    promo: int,
    rounding: int,
) -> None:
    rule = PriceRule(**{**PICKUP.__dict__, "per_minute": per_minute, "night_surcharge_bps": 1_500})
    base = FareInput(km, items, SURCHARGES, minutes, adjustment, helpers, floors, night)
    fare_only = calculate(rule, base).fare
    fare = calculate(
        rule,
        FareInput(
            **{
                **base.__dict__,
                "service_fee": service_fee,
                "commission_bps": commission,
                "discount": fare_only * promo // 100,
                "rounding_santim": rounding,
            }
        ),
    )
    assert sum(line.amount for line in fare.lines) == fare.total
    assert fare.total % rounding == 0
    assert abs(fare.rounding) * 2 <= rounding
    assert fare.total + fare.discount == fare.driver_earning + fare.platform_revenue
    assert fare.transport_fare >= rule.minimum_fare
    assert 0 <= fare.commission <= fare.fare
    assert fare.driver_earning == fare.fare - fare.commission


def _seeded_rule(code: str) -> PriceRule:
    """The placeholder row of migration 0009 for one category, as the engine reads it."""
    path = Path(__file__).parents[2] / (
        "migrations/versions/20261205_0009_pricing_rule_sets_and_commission.py"
    )
    spec = importlib.util.spec_from_file_location("m0009", path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    base, km, minimum, kg, extra, threshold, oversize, fragile, upright, helper, floor, wait = (
        module.RULES[code]
    )
    return PriceRule(
        base_fare=base, per_km=km, minimum_fare=minimum, included_weight_kg=kg,
        per_extra_kg=extra, oversize_threshold_cm=threshold, oversize_item_fee=oversize,
        handling_fees={"FRAGILE": fragile, "KEEP_UPRIGHT": upright}, helper_fee=helper,
        floor_fee=floor, waiting_per_minute=wait,
    )  # fmt: skip


def test_seed_rows_are_the_documented_placeholder_values() -> None:
    """DOC-16 §15: the seeded rows reproduce the worked examples."""
    assert _seeded_rule("MOTORCYCLE") == MOTORCYCLE
    assert _seeded_rule("PICKUP") == PICKUP
