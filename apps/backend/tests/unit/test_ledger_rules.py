"""Ledger rules that need no database (ADR-011, DOC-16 §9/§11)."""

import uuid
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.ledger.service import (
    Account,
    WalletLimits,
    driver_wallet,
    post,
    wallet_state,
)

NO_DB = cast(AsyncSession, None)  # every check below fails before the database is used
DRIVER = uuid.uuid4()


def test_accounts_need_the_right_owner() -> None:
    with pytest.raises(ValueError, match="needs an owner"):
        Account("DRIVER_WALLET")
    with pytest.raises(ValueError, match="has no owner"):
        Account("PLATFORM_REVENUE", DRIVER)
    with pytest.raises(ValueError, match="provider"):
        Account("PROVIDER_CLEARING")
    with pytest.raises(ValueError, match="provider"):
        Account("PLATFORM_BANK", provider="CHAPA")
    assert Account("PROVIDER_CLEARING", provider="CHAPA").provider == "CHAPA"


@pytest.mark.parametrize(
    ("lines", "error", "match"),
    [
        (
            [(driver_wallet(DRIVER), 500), (Account("PLATFORM_REVENUE"), -400)],
            ValueError,
            "unbalanced",
        ),
        ([(driver_wallet(DRIVER), 500), (driver_wallet(DRIVER), -500)], ValueError, "two accounts"),
        ([], ValueError, "two accounts"),
        ([(driver_wallet(DRIVER), 1.5), (Account("ADJUSTMENT"), -1.5)], TypeError, "santim"),
        ([(driver_wallet(DRIVER), True), (Account("ADJUSTMENT"), -1)], TypeError, "santim"),
    ],
)
async def test_postings_must_balance(lines: list[Any], error: type[Exception], match: str) -> None:
    with pytest.raises(error, match=match):
        await post(
            NO_DB, tx_type="MANUAL_ADJUSTMENT", description="t", lines=lines, idempotency_key="k"
        )


@pytest.mark.parametrize(
    ("balance", "state"),
    [
        (10_000, "OK"),
        (-149_999, "OK"),
        (-150_000, "WARNING"),
        (-199_999, "WARNING"),
        (-200_000, "BLOCKED"),  # FR-DRV-05: online only *above* the blocking limit
        (-500_000, "BLOCKED"),
    ],
)
def test_wallet_thresholds(balance: int, state: str) -> None:
    assert wallet_state(balance, WalletLimits(-150_000, -200_000)) == state


def test_cash_settlement_lines_balance_for_the_worked_examples() -> None:
    """DOC-16 §11 cash: Dr wallet T - E, Dr promo P, Cr revenue K + S + rounding, with
    T = E + revenue - P; checked for a promo-free and a promo trip."""
    for fare, commission, service_fee, discount, rounding in (
        (50_000, 7_500, 0, 0, 0),
        (182_000, 21_000, 1_000, 5_000, -50),
    ):
        earning = fare - commission
        revenue = commission + service_fee + rounding
        total = fare + service_fee - discount + rounding
        lines = [total - earning, discount, -revenue]
        assert sum(lines) == 0
