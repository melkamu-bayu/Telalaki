"""DOC-16 §7 cancellation fee arithmetic."""

from telalaki.modules.pricing.cancellation import (
    AFTER_ARRIVAL,
    AFTER_GRACE,
    NO_SHOW,
    FeeBasis,
    compute_fee,
)

BASIS = FeeBasis(transport_fare=60_000, base_fare=20_000, fare=80_000, commission_bps=1500)


def test_after_grace_is_the_fixed_fee() -> None:
    fee = compute_fee(AFTER_GRACE, 5000, 0, BASIS)
    assert (fee.amount, fee.commission) == (5000, 750)  # driver receives 42.50 ETB


def test_after_arrival_is_a_share_of_the_transport_fare_at_least_the_base_fare() -> None:
    assert compute_fee(AFTER_ARRIVAL, 0, 2000, BASIS).amount == 20_000  # 20 % = 120 < base 200
    big = FeeBasis(transport_fare=200_000, base_fare=20_000, fare=250_000, commission_bps=1500)
    fee = compute_fee(NO_SHOW, 0, 2000, big)
    assert (fee.amount, fee.commission) == (40_000, 6000)


def test_fee_never_exceeds_the_fare() -> None:
    tiny = FeeBasis(transport_fare=10_000, base_fare=15_000, fare=12_000, commission_bps=1500)
    assert compute_fee(AFTER_ARRIVAL, 0, 2000, tiny).amount == 12_000
    assert compute_fee(AFTER_GRACE, 50_000, 0, tiny).amount == 12_000


def test_commission_rounds_half_up() -> None:
    assert compute_fee(AFTER_GRACE, 4999, 0, BASIS).commission == 750  # 749.85
