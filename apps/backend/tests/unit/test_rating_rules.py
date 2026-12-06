"""Rating tag rules (DOC-11 CS-17, FR-DRV-20); checked before the database is used."""

import uuid
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.ratings.service import CUSTOMER_TAGS, DRIVER_TAGS, record

NO_DB = cast(AsyncSession, None)


@pytest.mark.parametrize(
    ("role", "tags"),
    [
        ("CUSTOMER", ["KEPT_WAITING"]),  # a driver-side tag, given by the customer
        ("DRIVER", ["OVERCHARGED"]),  # a customer-side tag, given by the driver
        ("CUSTOMER", ["ON_TIME", "ON_TIME"]),
    ],
)
async def test_tags_must_fit_the_side(role: str, tags: list[str]) -> None:
    with pytest.raises(AppError) as info:
        await record(
            NO_DB, trip_id=uuid.uuid4(), rater_role=role, rater_id=uuid.uuid4(),
            ratee_id=uuid.uuid4(), stars=3, tags=tags, comment=None,
        )  # fmt: skip
    assert info.value.status == 422


def test_tag_sets_match_the_customer_app_spec() -> None:
    assert {"ON_TIME", "CAREFUL_WITH_GOODS", "POLITE"} <= DRIVER_TAGS
    assert {"LATE", "RUDE", "DAMAGED_GOODS", "OVERCHARGED"} <= DRIVER_TAGS
    assert "OVERCHARGED" not in CUSTOMER_TAGS
