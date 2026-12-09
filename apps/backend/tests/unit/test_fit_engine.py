"""Fit engine rules F1-F7 (TC-FIT-001…010, DOC-15 §6.1, DOC-16 §14.2)."""

from collections.abc import Iterable
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from telalaki.modules.fleet.fit import (
    Capacity,
    FitResult,
    Handling,
    Item,
    LoadingHelp,
    Reason,
    evaluate_fit,
    suitable,
)

# Seeded categories (migration 0007) with the default fit matrix.
SMALL = {"DOCUMENTS", "SMALL_PARCEL", "GROCERIES", "RETAIL_GOODS", "SMALL_ELECTRONICS"}
MEDIUM = SMALL | {"BUSINESS_STOCK", "GENERAL", "HOUSEHOLD_ITEMS"}
LARGE = MEDIUM | {"LARGE_APPLIANCE", "FURNITURE"}
ALL = LARGE | {"CONSTRUCTION_MATERIALS"}
CATEGORIES = {
    "MOTORCYCLE": Capacity(frozenset(SMALL), 15, 50, 40, 40, Decimal("0.08"), True, 10, None, 3),
    "SEDAN": Capacity(frozenset(MEDIUM), 150, 100, 80, 45, Decimal("0.45"), True, 40, None, 10),
    "SUV_WAGON": Capacity(frozenset(LARGE), 250, 160, 100, 80, Decimal("1.2"), True, 70, None, 20),
    "CARGO_THREE_WHEELER": Capacity(
        frozenset(ALL), 500, 180, 130, 120, Decimal("2.0"), False, 150, 120, 40
    ),
    "PICKUP": Capacity(frozenset(ALL), 1000, 190, 150, 150, Decimal("3.5"), False, 300, 180, 60),
}
UP, LIFT, DRY = Handling.KEEP_UPRIGHT, Handling.TWO_PERSON_LIFT, Handling.KEEP_DRY
SOFA = Item("FURNITURE", 1, 60_000, 180, 85, 80, frozenset({LIFT}))
FRIDGE = Item("LARGE_APPLIANCE", 1, 70_000, 70, 70, 170, frozenset({UP, LIFT}))
TWO_HELPERS = LoadingHelp(helpers=2)


def _item(
    cargo: str = "GENERAL",
    qty: int = 1,
    g: int = 1_000,
    dims: tuple[int, int, int] = (10, 10, 10),
    flags: Iterable[Handling] = (),
) -> Item:
    return Item(cargo, qty, g, *dims, frozenset(flags))


def test_example_b_fit_per_category() -> None:
    """DOC-16 §14.2: only the pickup is suitable for the sofa and the upright refrigerator."""
    results = {c: evaluate_fit([SOFA, FRIDGE], cap, TWO_HELPERS) for c, cap in CATEGORIES.items()}
    assert Reason.CATEGORY_NOT_ALLOWED in results["MOTORCYCLE"].reasons
    assert Reason.CATEGORY_NOT_ALLOWED in results["SEDAN"].reasons
    assert Reason.ITEM_TOO_LARGE in results["SUV_WAGON"].reasons  # sofa 180 > 160 cm (and F5)
    assert (
        Reason.ITEM_TOO_LARGE in results["CARGO_THREE_WHEELER"].reasons
    )  # upright 170 > 120 cm (and F5)
    assert results["PICKUP"].ok
    assert suitable(results.items()) == ["PICKUP"]


def test_tc_fit_001_category_not_allowed() -> None:
    r = evaluate_fit([_item("FURNITURE", dims=(50, 40, 30))], CATEGORIES["SEDAN"])
    assert r.reasons == (Reason.CATEGORY_NOT_ALLOWED,)


def test_tc_fit_002_total_weight_boundary() -> None:
    cap = CATEGORIES["SEDAN"]  # 150 kg
    assert evaluate_fit([_item(qty=5, g=30_000)], cap).ok  # exactly 150 kg
    over = evaluate_fit([_item(qty=5, g=30_000), _item(g=1)], cap)
    assert over.reasons == (Reason.WEIGHT_EXCEEDED,)


def test_tc_fit_003_single_item_weight() -> None:
    cap = CATEGORIES["SEDAN"]  # 40 kg per piece
    assert evaluate_fit([_item(g=40_000)], cap).ok
    assert evaluate_fit([_item(g=40_001)], cap).reasons == (Reason.ITEM_TOO_HEAVY,)


def test_tc_fit_004_rotation_upright_and_load_height() -> None:
    box = Capacity(frozenset(ALL), 100, 50, 40, 40, Decimal("1"), True)
    tall = (30, 30, 45)  # fits only when laid on its side
    assert evaluate_fit([_item(dims=tall)], box).ok
    assert evaluate_fit([_item(dims=tall, flags=[UP])], box).reasons == (Reason.ITEM_TOO_LARGE,)
    # Upright footprint may still be turned on the floor.
    assert evaluate_fit([_item(dims=(40, 50, 30), flags=[UP])], box).ok
    # Open bed: the load height (180) applies, not the side height (150).
    pickup = CATEGORIES["PICKUP"]
    assert evaluate_fit([_item(dims=(60, 60, 175), flags=[UP])], pickup).ok
    assert evaluate_fit([_item(dims=(60, 60, 185), flags=[UP])], pickup).reasons == (
        Reason.ITEM_TOO_LARGE,
    )


def test_tc_fit_005_volume_with_fill_factor() -> None:
    pickup = CATEGORIES["PICKUP"]  # 3.5 m³ x 0.6 = 2.10 m³; sofa + fridge = 2.057 m³
    assert evaluate_fit([SOFA, FRIDGE], pickup, TWO_HELPERS).ok
    extra = _item("GENERAL", dims=(50, 50, 20))  # 0.05 m³ -> 2.107 m³
    assert evaluate_fit([SOFA, FRIDGE, extra], pickup, TWO_HELPERS).reasons == (
        Reason.VOLUME_EXCEEDED,
    )
    assert evaluate_fit([SOFA, FRIDGE, extra], pickup, TWO_HELPERS, Decimal("0.7")).ok


def test_tc_fit_006_pieces() -> None:
    cap = CATEGORIES["MOTORCYCLE"]  # 3 pieces
    assert evaluate_fit([_item("DOCUMENTS", qty=3, g=100)], cap).ok
    assert evaluate_fit([_item("DOCUMENTS", qty=4, g=100)], cap).reasons == (
        Reason.TOO_MANY_PIECES,
    )


def test_tc_fit_007_keep_dry_and_two_person_lift() -> None:
    bed = CATEGORIES["PICKUP"]
    dry = _item(flags=[DRY])
    assert evaluate_fit([dry], bed).reasons == (Reason.HANDLING_NOT_SUPPORTED,)
    covered = Capacity(**{**bed.__dict__, "weather_protected": True})
    assert evaluate_fit([dry], covered).ok
    lift = _item(flags=[LIFT])
    assert evaluate_fit([lift], bed).reasons == (Reason.HANDLING_NOT_SUPPORTED,)
    assert evaluate_fit([lift], bed, LoadingHelp(helpers=1)).ok
    assert evaluate_fit([lift], bed, LoadingHelp(two_people_confirmed=True)).ok


def test_tc_fit_009_driver_vehicle_is_checked() -> None:
    """A pickup with a 150 cm bed never gets the 180 cm sofa, although the category does.

    A registered vehicle has no separate load height: for open beds the driver measures the
    safe load height as the cargo height (DS-08)."""
    vehicle = Capacity(
        **{
            **CATEGORIES["PICKUP"].__dict__,
            "length_cm": 150,
            "width_cm": 140,
            "height_cm": 150,
            "max_load_height_cm": None,
        }
    )
    assert evaluate_fit([SOFA], CATEGORIES["PICKUP"], TWO_HELPERS).ok
    assert evaluate_fit([SOFA], vehicle, TWO_HELPERS).reasons == (Reason.ITEM_TOO_LARGE,)


def test_tc_fit_010_every_failing_rule_is_reported_in_order() -> None:
    cap = CATEGORIES["MOTORCYCLE"]
    r = evaluate_fit([_item("FURNITURE", qty=5, g=20_000, dims=(200, 100, 100), flags=[LIFT])], cap)
    assert r.reasons == tuple(Reason)
    assert not r.ok
    assert FitResult().ok


def test_invalid_input_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one item"):
        evaluate_fit([], CATEGORIES["PICKUP"])
    with pytest.raises(ValueError, match="quantity"):
        _item(qty=0)
    with pytest.raises(ValueError, match="fill factor"):
        evaluate_fit([_item()], CATEGORIES["PICKUP"], fill_factor=Decimal("0"))


# --- TC-FIT-008: a vehicle within its category limits never passes goods the category fails.
CARGO = sorted(ALL)
items_st = st.lists(
    st.builds(
        Item,
        cargo_category=st.sampled_from(CARGO),
        quantity=st.integers(1, 5),
        weight_g=st.integers(0, 400_000),
        length_cm=st.integers(1, 300),
        width_cm=st.integers(1, 200),
        height_cm=st.integers(1, 250),
        handling=st.frozensets(st.sampled_from(list(Handling))),
    ),
    min_size=1,
    max_size=6,
)


@st.composite
def category_and_vehicle(draw: st.DrawFn) -> tuple[Capacity, Capacity]:
    def opt(top: int) -> int | None:
        return draw(st.one_of(st.none(), st.integers(1, top)))

    category = Capacity(
        allowed_cargo=frozenset(draw(st.sets(st.sampled_from(CARGO)))),
        max_weight_kg=draw(st.integers(1, 3000)),
        length_cm=draw(st.integers(1, 500)),
        width_cm=draw(st.integers(1, 250)),
        height_cm=draw(st.integers(1, 250)),
        volume_m3=Decimal(draw(st.integers(1, 2500))) / 100,
        weather_protected=draw(st.booleans()),
        max_single_item_weight_kg=opt(1000),
        max_load_height_cm=opt(300),
        max_pieces=opt(100),
    )

    def at_most(value: int | None) -> int | None:
        return value if value is None else draw(st.integers(1, value))

    load = category.max_load_height_cm
    vehicle = Capacity(
        allowed_cargo=category.allowed_cargo,
        max_weight_kg=draw(st.integers(1, category.max_weight_kg)),
        length_cm=draw(st.integers(1, category.length_cm)),
        width_cm=draw(st.integers(1, category.width_cm)),
        height_cm=draw(st.integers(1, category.height_cm)),
        volume_m3=Decimal(draw(st.integers(1, int(category.volume_m3 * 100)))) / 100,
        weather_protected=category.weather_protected and draw(st.booleans()),
        max_single_item_weight_kg=at_most(category.max_single_item_weight_kg)
        if category.max_single_item_weight_kg is not None
        else opt(1000),
        # Usable height never above the category's usable height.
        max_load_height_cm=None if load is None else draw(st.integers(1, load)),
        max_pieces=at_most(category.max_pieces) if category.max_pieces is not None else opt(100),
    )
    if load is None and vehicle.height_cm > category.height_cm:  # pragma: no cover - guarded above
        raise AssertionError
    return category, vehicle


@settings(max_examples=10_000, deadline=None)
@given(category_and_vehicle(), items_st, st.integers(0, 2), st.booleans())
def test_tc_fit_008_vehicle_never_passes_what_its_category_fails(
    caps: tuple[Capacity, Capacity], items: list[Item], helpers: int, confirmed: bool
) -> None:
    category, vehicle = caps
    help_ = LoadingHelp(helpers, confirmed)
    if evaluate_fit(items, vehicle, help_).ok:
        assert evaluate_fit(items, category, help_).ok
