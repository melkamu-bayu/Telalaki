import datetime as dt
import decimal
import uuid

import pytest

from telalaki.modules.audit.service import canonical_json, compute_row_hash

BASE = {
    "occurred_at": "2026-12-05T09:52:00.000000+00:00",
    "actor_type": "ADMIN",
    "actor_id": str(uuid.UUID(int=1)),
    "action": "driver.approve",
    "entity_type": "driver",
    "entity_id": "d-1",
    "before_state": {"status": "PENDING_REVIEW"},
    "after_state": {"status": "ACTIVE"},
    "reason": None,
    "ip_address": "196.188.1.10",
    "user_agent": None,
    "request_id": None,
}


def test_canonical_json_ignores_key_order() -> None:
    reordered = dict(reversed(list(BASE.items())))
    assert canonical_json(BASE) == canonical_json(reordered)


def test_hash_changes_with_any_field_or_previous_hash() -> None:
    original = compute_row_hash(None, BASE)
    assert compute_row_hash(None, BASE) == original
    for key in BASE:
        changed = {**BASE, key: "tampered"}
        assert compute_row_hash(None, changed) != original, key
    assert compute_row_hash("a" * 64, BASE) != original


@pytest.mark.parametrize("value", [decimal.Decimal("1.5"), dt.datetime.now(dt.UTC)])
def test_values_that_do_not_round_trip_are_rejected(value: object) -> None:
    with pytest.raises(TypeError):
        canonical_json({**BASE, "after_state": {"x": value}})
