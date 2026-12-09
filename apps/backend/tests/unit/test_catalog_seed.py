"""Seed of migration 0007 against the documented rules (DOC-09 §12, DOC-15 §2 and §6.1)."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from telalaki.modules.catalog.service import SIZE_PRESETS
from telalaki.modules.fleet.models import CARGO_SPACE_TYPES, VEHICLE_CLASSES

MIGRATION = (
    Path(__file__).parents[2]
    / "migrations/versions/20261205_0007_catalog_and_vehicle_categories.py"
)
VEHICLE_DOCS = {"LIBRE", "INSURANCE", "INSPECTION", "OWNER_AUTHORISATION", "OTHER"}
PHOTO_ANGLES = {
    "FRONT", "BACK", "LEFT", "RIGHT", "CARGO_AREA", "CARRIER_BOX", "TRUNK", "INTERIOR_SEATS_FOLDED",
}  # fmt: skip


@pytest.fixture(scope="module")
def seed() -> ModuleType:
    spec = importlib.util.spec_from_file_location("m0007", MIGRATION)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _allowed(seed: ModuleType, cargo: str) -> set[str]:
    prohibited = {c[0] for c in seed.CARGO if c[-1]}
    return set() if cargo in prohibited else set(seed.FIT.get(cargo, set()))


def test_fit_matrix_matches_doc15(seed: ModuleType) -> None:
    every = {"MOTORCYCLE", "SEDAN", "SUV_WAGON", "CARGO_THREE_WHEELER", "PICKUP", "TRUCK_SMALL",
             "TRUCK_MEDIUM"}  # fmt: skip
    assert _allowed(seed, "DOCUMENTS") == every
    assert _allowed(seed, "GENERAL") == every - {"MOTORCYCLE"}
    assert _allowed(seed, "FURNITURE") == every - {"MOTORCYCLE", "SEDAN"}
    assert _allowed(seed, "CONSTRUCTION_MATERIALS") == {
        "CARGO_THREE_WHEELER", "PICKUP", "TRUCK_SMALL", "TRUCK_MEDIUM",
    }  # fmt: skip
    for prohibited in ("HAZARDOUS", "WEAPONS", "LIVE_ANIMALS", "ILLEGAL_GOODS"):
        assert _allowed(seed, prohibited) == set()
    bookable = {c[0] for c in seed.CARGO if not c[-1]}
    assert set(seed.FIT) == bookable  # every bookable category has a row


def test_vehicle_seed_is_valid(seed: ModuleType) -> None:
    for row in seed.VEHICLES:
        code, cls, space = row[0], row[1], row[2]
        docs, photos, (in_production, elsewhere) = row[15], row[16], row[17]
        assert cls in VEHICLE_CLASSES, code
        assert space in CARGO_SPACE_TYPES, code
        assert set(docs) <= VEHICLE_DOCS, code
        assert set(photos) <= PHOTO_ANGLES, code
        assert {"LIBRE", "INSURANCE"} <= set(docs), code
        if cls in {"TWO_WHEELER", "PASSENGER_CAR", "SUV_WAGON"}:
            # Legal gates Q-17/Q-18: never active in production from the seed (D-17).
            assert not in_production, code
            assert elsewhere, code
    pilot = {r[0] for r in seed.VEHICLES if r[17][0]}
    assert pilot == {"CARGO_THREE_WHEELER", "PICKUP"}
    trucks = {r[0]: r[17] for r in seed.VEHICLES if r[1].startswith("TRUCK")}
    assert all(active == (False, False) for active in trucks.values())


def test_service_type_defaults_refer_to_seeded_codes(seed: ModuleType) -> None:
    cargo = {c[0] for c in seed.CARGO if not c[-1]}
    codes = [s[0] for s in seed.SERVICE_TYPES]
    assert codes == ["EXPRESS", "SHOPPING", "SHOP_TO_CUSTOMER", "FURNITURE", "APPLIANCE",
                     "HOUSEHOLD_ITEMS", "BUSINESS", "GENERAL"]  # fmt: skip
    for code, _en, am, defaults, presets, helpers, loading in seed.SERVICE_TYPES:
        assert am, code
        assert set(defaults) <= cargo, code
        assert set(presets) <= set(SIZE_PRESETS), code
        # FR-CUS-08: helpers for furniture, appliance and household items by default.
        assert helpers == (code in {"FURNITURE", "APPLIANCE", "HOUSEHOLD_ITEMS"}), code
        # DOC-09 §12: express and shopping have no loading step.
        assert loading == (code not in {"EXPRESS", "SHOPPING"}), code


def test_cargo_flags(seed: ModuleType) -> None:
    rows = {c[0]: c for c in seed.CARGO}
    for code in ("FURNITURE", "LARGE_APPLIANCE"):
        assert rows[code][3:7] == (500, True, True, True)  # 5 %, helpers, dimensions, photo
    assert rows["HOUSEHOLD_ITEMS"][5] is True  # requires dimensions
    assert rows["CONSTRUCTION_MATERIALS"][3] == 1000


def test_size_presets_are_cr001_values() -> None:
    assert SIZE_PRESETS == {
        "ENVELOPE": (35, 25, 2, 500),
        "SMALL_BOX": (30, 30, 30, 5_000),
        "MEDIUM_BOX": (50, 40, 40, 15_000),
        "LARGE_BOX": (80, 60, 60, 30_000),
    }
