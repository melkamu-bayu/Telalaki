import pytest

from telalaki.core.ids import uuid7


def test_version_and_variant() -> None:
    u = uuid7()
    assert u.version == 7
    assert u.variant == "specified in RFC 4122"


def test_sortable_by_time() -> None:
    ids = [uuid7(timestamp_ms=t) for t in (1_000, 2_000, 3_000)]
    assert ids == sorted(ids)


def test_timestamp_is_encoded() -> None:
    assert uuid7(timestamp_ms=1_733_400_000_000).int >> 80 == 1_733_400_000_000


def test_unique() -> None:
    assert len({uuid7() for _ in range(10_000)}) == 10_000


def test_rejects_out_of_range() -> None:
    with pytest.raises(ValueError, match="out of range"):
        uuid7(timestamp_ms=1 << 48)
