"""Legal version rules for app-config and consent (M2.4)."""

import pytest

from telalaki.modules.catalog.service import _published, is_draft


@pytest.mark.parametrize("version", ["draft", "draft-2026-12", "DRAFT-1"])
def test_draft_versions(version: str) -> None:
    assert is_draft(version)
    assert _published(version, production=False) == version
    assert _published(version, production=True) is None


@pytest.mark.parametrize("value", [None, "", 3, {"v": 1}])
def test_missing_or_malformed_version_is_unpublished(value: object) -> None:
    assert _published(value, production=False) is None


def test_released_version_is_published_everywhere() -> None:
    assert _published("2027-01", production=True) == "2027-01"
