"""Pure rules of bookings and dispatch (M5): trip state machine (DOC-15 §3), driver score
(DOC-15 §6), own-vehicle capacity (FR-SYS-16), delivery codes (DOC-18 §6), idempotency hash
(DOC-10 §8) and booking input validation."""

import os
import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from telalaki.core.errors import AppError
from telalaki.core.idempotency import parse_key, request_hash
from telalaki.core.security.field_encryption import FieldEncryptionError, LocalAesGcmEncryptor
from telalaki.modules.bookings.codes import TripSecrets
from telalaki.modules.bookings.progress import DRIVER_EVENTS, TARGET
from telalaki.modules.bookings.schemas import TripCreate
from telalaki.modules.bookings.state import ALLOWED, can_move
from telalaki.modules.dispatch.config import Weights
from telalaki.modules.dispatch.engine import score
from telalaki.modules.fleet.dispatch import own_capacity
from telalaki.modules.fleet.fit import Handling, Item, LoadingHelp, evaluate_fit

WEIGHTS = Weights(distance=0.6, rating=0.15, acceptance=0.15, idle=0.1)


def test_state_machine_matches_doc_15() -> None:
    assert can_move("SEARCHING", "DRIVER_ASSIGNED")
    assert can_move("SEARCHING", "NO_DRIVER_FOUND")
    assert can_move("DRIVER_ASSIGNED", "SEARCHING")  # driver cancels: re-dispatch
    assert can_move("DELIVERED", "COMPLETED")
    assert not can_move("SEARCHING", "IN_TRANSIT")
    assert not can_move("IN_TRANSIT", "CANCELLED")  # after pickup only "cannot deliver"
    for terminal in ("COMPLETED", "CANCELLED", "NO_DRIVER_FOUND"):
        assert terminal not in ALLOWED


def test_score_formula() -> None:
    # At the pickup, best rating, always accepts, idle an hour: the maximum.
    assert score(0, 3000, 5.0, 1.0, 60, WEIGHTS) == Decimal("1.0")
    # At the edge of the radius, lowest rating, never accepts, just finished a trip.
    assert score(3000, 3000, 1.0, 0.0, 0, WEIGHTS) == Decimal("0.0")
    # 1.5 of 3 km, rating 4.6, acceptance 0.9, idle 30 min.
    expected = 0.6 * 0.5 + 0.15 * (3.6 / 4) + 0.15 * 0.9 + 0.1 * 0.5
    assert score(1500, 3000, 4.6, 0.9, 30, WEIGHTS) == Decimal(str(round(expected, 4)))
    # New drivers score in the middle for rating and acceptance; never had a trip = idle.
    assert score(1500, 3000, None, None, None, WEIGHTS) == Decimal("0.55")
    assert score(1000, 3000, 4.0, 0.8, 10, WEIGHTS) > score(2000, 3000, 4.0, 0.8, 10, WEIGHTS)


def _vehicle(**kw: Any) -> Any:
    base = {
        "cargo_length_cm": 180,
        "cargo_width_cm": 140,
        "cargo_height_cm": 150,
        "capacity_kg": 900,
        "has_weather_cover": False,
    }
    return SimpleNamespace(**(base | kw))


PICKUP = SimpleNamespace(
    max_length_cm=190,
    max_width_cm=150,
    max_height_cm=150,
    max_load_height_cm=180,
    max_weight_kg=1000,
    max_volume_m3=Decimal("3.50"),
    is_weather_protected=False,
    max_single_item_weight_kg=None,
    max_pieces=None,
)
FRIDGE = Item("LARGE_APPLIANCE", 1, 70_000, 70, 70, 170, frozenset({Handling.KEEP_UPRIGHT}))


def test_own_capacity_uses_the_registered_vehicle_within_category_limits() -> None:
    cap = own_capacity(_vehicle(capacity_kg=5000, cargo_length_cm=400), PICKUP, frozenset({"X"}))
    assert cap.max_weight_kg == 1000  # never above the category
    assert cap.length_cm == 190
    assert cap.volume_m3 == Decimal("3.50")  # 3.99 m³ measured, capped by the category
    assert cap.max_load_height_cm == 180  # open bed: the safe load height
    assert cap.weather_protected is False
    assert own_capacity(_vehicle(has_weather_cover=True), PICKUP, frozenset()).weather_protected


def test_offer_time_fit_differs_from_the_category() -> None:
    allowed = frozenset({"LARGE_APPLIANCE"})
    roomy = own_capacity(_vehicle(), PICKUP, allowed)
    assert evaluate_fit([FRIDGE], roomy, LoadingHelp()).ok  # 170 cm upright under 180 cm
    light = own_capacity(_vehicle(capacity_kg=50), PICKUP, allowed)
    assert not evaluate_fit([FRIDGE], light, LoadingHelp()).ok
    short = own_capacity(_vehicle(cargo_length_cm=60), PICKUP, allowed)
    assert not evaluate_fit([FRIDGE], short, LoadingHelp()).ok


def test_delivery_code_is_hashed_bound_and_encrypted() -> None:
    secrets = TripSecrets(os.urandom(32), LocalAesGcmEncryptor(os.urandom(32)))
    trip, other = uuid.uuid4(), uuid.uuid4()
    code = secrets.new_delivery_code(trip)
    plain = secrets.reveal_delivery_code(trip, code.encrypted)
    assert len(plain) == 4
    assert plain.isdigit()
    assert secrets.verify_delivery_code(trip, plain, code.hash)
    assert not secrets.verify_delivery_code(other, plain, code.hash)  # bound to the trip
    wrong = f"{(int(plain) + 1) % 10_000:04d}"
    assert not secrets.verify_delivery_code(trip, wrong, code.hash)
    assert not secrets.verify_delivery_code(trip, "12a4", code.hash)
    with pytest.raises(FieldEncryptionError):  # another row's ciphertext fails
        secrets.reveal_delivery_code(other, code.encrypted)
    token, digest = secrets.new_tracking_token()
    assert token not in digest
    with pytest.raises(ValueError, match="pepper"):
        TripSecrets(b"short", LocalAesGcmEncryptor(os.urandom(32)))


def test_idempotency_key_and_hash() -> None:
    key = str(uuid.uuid4())
    assert parse_key(key.upper()) == key
    for bad in (None, "", "not-a-uuid"):
        with pytest.raises(AppError):
            parse_key(bad)
    assert request_hash({"a": 1, "b": [1, 2]}) == request_hash({"b": [1, 2], "a": 1})
    assert request_hash({"a": 1}) != request_hash({"a": 2})


def _create(**kw: Any) -> dict[str, Any]:
    return {
        "quote_id": str(uuid.uuid4()),
        "payment_method": "CASH",
        "receiver": {"name": "Mulu", "phone": "0922000111"},
        "cargo": {"prohibited_goods_declared": True},
        **kw,
    }


def test_booking_input_rules() -> None:
    body = TripCreate.model_validate(_create())
    assert body.receiver.phone == "+251922000111"
    bad: list[dict[str, Any]] = [
        _create(receiver={"name": "Mulu", "phone": "+254700000000"}),
        _create(cargo={"prohibited_goods_declared": False}),
        _create(customer_order_reference="SO;DROP"),
        _create(payment_method="CARD"),
        _create(
            cargo={"prohibited_goods_declared": True, "declared_value": {"amount": 20_000_001}}
        ),
        _create(
            cargo={"prohibited_goods_declared": True, "photo_file_ids": [str(uuid.uuid4())] * 2}
        ),
        _create(extra="x"),
    ]
    for b in bad:
        with pytest.raises(ValidationError):
            TripCreate.model_validate(b)


def test_driver_events_follow_the_state_machine() -> None:
    for status, events in DRIVER_EVENTS.items():
        for event in events:
            assert can_move(status, TARGET[event]), (status, event)
    # No driver event after delivery, and no cancelling once the goods are loaded.
    assert "DELIVERED" not in DRIVER_EVENTS
    assert all("DRIVER_CANCEL" not in DRIVER_EVENTS[s] for s in ("LOADING", "IN_TRANSIT"))
