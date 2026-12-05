"""Input rules of staff review and catalog settings (M3.4)."""

import pytest
from pydantic import ValidationError

from telalaki.modules.catalog.admin_schemas import ServiceTypePatch
from telalaki.modules.fleet.admin_schemas import VehicleCategoryIn
from telalaki.modules.fleet.review_schemas import (
    DocumentReviewIn,
    VehicleReviewIn,
    format_reason,
    split_reason,
)


def test_rejections_need_a_reason_code() -> None:
    with pytest.raises(ValidationError):
        DocumentReviewIn(decision="REJECT")
    with pytest.raises(ValidationError):
        DocumentReviewIn(decision="REJECT", reason_code="OTHER")  # OTHER needs a note
    with pytest.raises(ValidationError):
        DocumentReviewIn(decision="APPROVE", reason_code="BLURRY_IMAGE")
    ok = DocumentReviewIn(decision="REJECT", reason_code="OTHER", note="Wrong document")
    assert ok.reason_code == "OTHER"


def test_vehicle_review_refuses_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        VehicleReviewIn.model_validate({"decision": "APPROVE", "status": "APPROVED"})


@pytest.mark.parametrize(
    ("code", "note", "stored"),
    [("MISMATCH", None, "MISMATCH"), ("OTHER", "Plate: unreadable", "OTHER: Plate: unreadable")],
)
def test_reason_round_trip(code: str, note: str | None, stored: str) -> None:
    assert format_reason(code, note) == stored
    assert split_reason(stored) == (code, note)
    assert split_reason(None) == (None, None)


def test_service_type_settings_are_checked() -> None:
    assert ServiceTypePatch(size_presets=["ENVELOPE"]).size_presets == ["ENVELOPE"]
    with pytest.raises(ValidationError):
        ServiceTypePatch(size_presets=["HUGE"])
    with pytest.raises(ValidationError):
        ServiceTypePatch(stuck_alert_minutes={"COMPLETED": 10})
    with pytest.raises(ValidationError):
        ServiceTypePatch(stuck_alert_minutes={"LOADING": 0})


def test_vehicle_category_lists_do_not_repeat() -> None:
    body = {
        "code": "VAN", "vehicle_class": "TRUCK_SMALL", "cargo_space_type": "CLOSED_BOX",
        "name_en": "Van", "name_am": "ቫን", "max_weight_kg": 1500, "max_volume_m3": "6.5",
        "max_length_cm": 300, "max_width_cm": 170, "max_height_cm": 140,
        "required_documents": ["LIBRE"], "required_photos": ["FRONT", "FRONT"],
    }  # fmt: skip
    with pytest.raises(ValidationError):
        VehicleCategoryIn.model_validate(body)
    with pytest.raises(ValidationError):
        VehicleCategoryIn.model_validate(body | {"required_documents": ["OWNER_AUTHORISATION"]})
    assert VehicleCategoryIn.model_validate(body | {"required_photos": ["FRONT"]}).code == "VAN"
