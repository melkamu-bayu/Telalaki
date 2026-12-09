"""Customer cancellation fees (DOC-16 §7).

| Scenario | Condition | Fee [BASELINE] |
|---|---|---|
| C0 | while ``SEARCHING`` | 0 |
| C1 | within the grace period (120 s) after assignment | 0 |
| C2 ``CUSTOMER_AFTER_GRACE`` | after the grace period, before arrival | 50 ETB; waived when the
  driver is more than 10 min later than the ETA given at assignment |
| C3 ``CUSTOMER_AFTER_ARRIVAL`` | after the driver arrived | 20 % of the transport fare, at
  least the base fare |
| C4 ``CUSTOMER_NO_SHOW`` | driver waited 15 min and called twice | as C3 |

The driver receives the fee less the trip's commission rate; the fee is never more than the
trip's fare. Rules come from ``cancellation_fee_rules`` (a vehicle category's own rule wins
over the city default); with no rule for the city the fee is 0.
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.pricing.engine import bps
from telalaki.modules.pricing.models import CancellationFeeRule, Quote

AFTER_GRACE, AFTER_ARRIVAL, NO_SHOW = (
    "CUSTOMER_AFTER_GRACE",
    "CUSTOMER_AFTER_ARRIVAL",
    "CUSTOMER_NO_SHOW",
)
DEFAULT_GRACE_S = 120


@dataclass(frozen=True)
class FeeBasis:
    """What the fee is computed from: the quote's locked figures."""

    transport_fare: int
    base_fare: int
    fare: int
    commission_bps: int


@dataclass(frozen=True)
class Fee:
    amount: int
    commission: int  # Kc; the driver receives amount - commission


async def fee_basis(session: AsyncSession, quote_id: uuid.UUID) -> FeeBasis:
    q = await session.get(Quote, quote_id)
    if q is None:
        raise LookupError(f"quote {quote_id} not found")
    b = q.breakdown
    base = next((int(ln["amount"]) for ln in b["lines"] if ln["code"] == "BASE_FARE"), 0)
    return FeeBasis(
        transport_fare=int(b["transport_fare"]),
        base_fare=base,
        fare=int(b["fare"]),
        commission_bps=int(b["commission_bps"]),
    )


async def fee_rule(
    session: AsyncSession,
    city_id: uuid.UUID,
    vehicle_category_id: uuid.UUID,
    scenario: str,
    at: dt.datetime,
) -> CancellationFeeRule | None:
    return await session.scalar(
        select(CancellationFeeRule)
        .where(
            CancellationFeeRule.city_id == city_id,
            CancellationFeeRule.scenario == scenario,
            or_(
                CancellationFeeRule.vehicle_category_id == vehicle_category_id,
                CancellationFeeRule.vehicle_category_id.is_(None),
            ),
            CancellationFeeRule.effective_from <= at,
            or_(CancellationFeeRule.effective_to.is_(None), CancellationFeeRule.effective_to > at),
        )
        .order_by(
            CancellationFeeRule.vehicle_category_id.is_(None),  # category rule first
            CancellationFeeRule.effective_from.desc(),
        )
        .limit(1)
    )


def compute_fee(scenario: str, fixed_santim: int, fee_bps: int, basis: FeeBasis) -> Fee:
    amount = fixed_santim + bps(basis.transport_fare, fee_bps)
    if scenario in (AFTER_ARRIVAL, NO_SHOW):
        amount = max(amount, basis.base_fare)
    amount = min(amount, basis.fare)
    return Fee(amount=amount, commission=bps(amount, basis.commission_bps))


async def grace_seconds(
    session: AsyncSession, city_id: uuid.UUID, vehicle_category_id: uuid.UUID, at: dt.datetime
) -> int:
    rule = await fee_rule(session, city_id, vehicle_category_id, AFTER_GRACE, at)
    return rule.grace_seconds if rule else DEFAULT_GRACE_S


async def cancellation_fee(
    session: AsyncSession,
    *,
    city_id: uuid.UUID,
    vehicle_category_id: uuid.UUID,
    quote_id: uuid.UUID,
    scenario: str,
    at: dt.datetime,
) -> Fee:
    rule = await fee_rule(session, city_id, vehicle_category_id, scenario, at)
    if rule is None:
        return Fee(0, 0)
    basis = await fee_basis(session, quote_id)
    return compute_fee(scenario, rule.fee_santim, rule.fee_bps_of_fare, basis)
