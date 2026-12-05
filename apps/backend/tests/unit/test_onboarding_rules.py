"""Input rules of driver onboarding bodies (FR-DRV-02/03)."""

import pytest
from pydantic import ValidationError

from telalaki.modules.drivers.onboarding_schemas import DriverDocumentIn, DriverProfilePatch
from telalaki.modules.fleet.onboarding_schemas import VehicleIn

BASE = {
    "category_code": "PICKUP", "make": "Toyota", "model": "Hilux", "colour": "White",
    "plate_region": " aa ", "plate_code": "3", "plate_number": "b-12 345",
    "capacity_kg": 900, "cargo_length_cm": 180, "cargo_width_cm": 140, "cargo_height_cm": 150,
}  # fmt: skip


def test_plate_parts_are_normalised() -> None:
    v = VehicleIn(**BASE)
    assert (v.plate_region, v.plate_code, v.plate_number) == ("AA", "3", "B12345")


@pytest.mark.parametrize("field", ["capacity_kg", "cargo_length_cm", "cargo_height_cm"])
def test_measurements_must_be_positive(field: str) -> None:
    with pytest.raises(ValidationError):
        VehicleIn(**{**BASE, field: 0})


def test_unknown_fields_are_refused() -> None:
    with pytest.raises(ValidationError):
        VehicleIn(**{**BASE, "status": "APPROVED"})
    with pytest.raises(ValidationError):
        DriverDocumentIn(doc_type="PASSPORT", front_file_id="0" * 32, status="APPROVED")  # type: ignore[call-arg]


def test_profile_patch_checks_the_contact_phone() -> None:
    assert DriverProfilePatch(emergency_contact_phone="0922000000").emergency_contact_phone == (
        "+251922000000"
    )
    with pytest.raises(ValidationError):
        DriverProfilePatch(emergency_contact_phone="12345")
