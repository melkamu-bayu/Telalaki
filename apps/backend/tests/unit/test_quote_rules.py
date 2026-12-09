"""Quote building blocks without a database (DOC-16 §2, §17; API-037 validation)."""

from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from telalaki.core.errors import AppError
from telalaki.integrations.routes import DistanceSource, Point, estimated_route, great_circle_m
from telalaki.modules.pricing.quoting import guard_rule_set
from telalaki.modules.pricing.schemas import ItemIn


def test_estimated_route_is_straight_line_times_detour() -> None:
    merkato, saris = Point(9.0108, 38.7613), Point(8.9806, 38.7578)
    straight = great_circle_m(merkato, saris)
    assert 3_300 < straight < 3_400  # about 3.4 km apart
    route = estimated_route(merkato, saris)
    assert route.source is DistanceSource.ESTIMATED
    assert route.polyline is None
    assert abs(route.distance_m - straight * 1.35) <= 1
    assert route.duration_s == round(route.distance_m * 3.6 / 20)  # 20 km/h placeholder
    assert estimated_route(merkato, merkato).distance_m == 0


@pytest.mark.parametrize(
    ("rule_set", "production", "refused"),
    [
        (None, False, True),
        (None, True, True),
        (SimpleNamespace(is_placeholder=True), True, True),
        (SimpleNamespace(is_placeholder=True), False, False),
        (SimpleNamespace(is_placeholder=False), True, False),
    ],
)
def test_placeholder_guard(rule_set: Any, production: bool, refused: bool) -> None:
    """ADR-017: the guard takes only the environment; nothing else can switch it off."""
    if refused:
        with pytest.raises(AppError) as exc:
            guard_rule_set(rule_set, production=production)
        assert (exc.value.status, exc.value.code) == (503, "PRICING_NOT_APPROVED")
    else:
        assert guard_rule_set(rule_set, production=production) is rule_set


ITEM = {"cargo_category_id": "0193a1d2-0000-7000-8000-000000000001", "description": "Box",
        "quantity": 1, "weight_per_piece_g": 1_000}  # fmt: skip


@pytest.mark.parametrize(
    "extra",
    [
        {},  # no size at all
        {"length_cm": 10, "width_cm": 10},  # incomplete dimensions
        {"length_cm": 10, "width_cm": 10, "height_cm": 10, "size_preset": "SMALL_BOX"},
        {"length_cm": 10, "width_cm": 10, "height_cm": 0},
        {"size_preset": "SMALL_BOX", "colour": "red"},  # unknown field
    ],
)
def test_item_size_is_dimensions_or_preset(extra: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ItemIn.model_validate(ITEM | extra)


def test_valid_items() -> None:
    assert ItemIn.model_validate(ITEM | {"size_preset": "SMALL_BOX"}).size_preset == "SMALL_BOX"
    item = ItemIn.model_validate(ITEM | {"length_cm": 5, "width_cm": 4, "height_cm": 3})
    assert (item.length_cm, item.width_cm, item.height_cm) == (5, 4, 3)
