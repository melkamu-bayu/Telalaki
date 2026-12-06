"""Dashboard, alerts and customers under /v1/admin (API-210/211, API-220…223; DOC-13 §4/§5).

Customers have no city: a grant scoped to cities sees the customers with a trip there.
"""

import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status

from telalaki.core.deps import DbSession, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.bookings.api import (
    TripFilters,
    customer_in_cities,
    customers_in,
    trip_page,
)
from telalaki.modules.customers.api import customer_page, customer_row, set_status
from telalaki.modules.ledger.api import customers_owing, receivable_balance
from telalaki.modules.payments.api import payments_of
from telalaki.modules.ratings.api import user_ratings
from telalaki.modules.reporting import service
from telalaki.modules.reporting.schemas import (
    AlertsOut,
    CustomerDetailOut,
    CustomersOut,
    CustomerStatusIn,
    DashboardOut,
    MoneyOut,
)
from telalaki.modules.support.api import tickets_of

router = APIRouter(prefix="/v1/admin", tags=["admin-dashboard"])
Dashboard = Annotated[AdminPrincipal, Depends(require("dashboard.view"))]
CustomersView = Annotated[AdminPrincipal, Depends(require("customers.view"))]
CustomersSuspend = Annotated[AdminPrincipal, Depends(require("customers.suspend"))]
NO_STORE = {"Cache-Control": "no-store"}


def _cities(principal: AdminPrincipal, permission: str) -> frozenset[uuid.UUID] | None:
    return principal.permissions.get(permission)


@router.get("/dashboard/summary")
async def summary(
    principal: Dashboard,
    session: DbSession,
    response: Response,
    period: Literal["today", "7d", "30d", "12m", "custom"] = "today",
    from_: Annotated[dt.date | None, Query(alias="from")] = None,
    to: dt.date | None = None,
) -> DashboardOut:
    """API-210 (FR-ADM-DSH-01). Periods end now; ``custom`` takes whole days ``from``…``to``
    (Ethiopian time)."""
    response.headers.update(NO_STORE)
    start, end = service.period_bounds(period, from_, to, dt.datetime.now(dt.UTC))
    return await service.dashboard(
        session, _cities(principal, "dashboard.view"), start, end, period
    )


@router.get("/dashboard/alerts")
async def alerts(principal: Dashboard, session: DbSession, response: Response) -> AlertsOut:
    """API-211 (FR-ADM-DSH-02): SOS, stuck trips, GPS lost, failed payments (24 h),
    documents expiring within 7 days."""
    response.headers.update(NO_STORE)
    return await service.alerts(
        session, _cities(principal, "dashboard.view"), dt.datetime.now(dt.UTC)
    )


async def _visible_customer(
    session: DbSession, principal: AdminPrincipal, permission: str, customer_id: uuid.UUID
) -> None:
    cities = _cities(principal, permission)
    if cities is not None and not await customer_in_cities(session, customer_id, cities):
        raise AppError(404, "NOT_FOUND", "Not found")


@router.get("/customers")
async def list_customers(
    principal: CustomersView,
    session: DbSession,
    response: Response,
    status_: Annotated[Literal["ACTIVE", "SUSPENDED"] | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(min_length=2, max_length=100)] = None,
    registered_from: dt.datetime | None = None,
    registered_to: dt.datetime | None = None,
    has_balance: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> CustomersOut:
    """API-220 (AS-06): newest first; ``q`` is a phone number or part of a name;
    ``has_balance`` keeps customers with unpaid fees."""
    response.headers.update(NO_STORE)
    cities = _cities(principal, "customers.view")
    rows, total = await customer_page(
        session,
        within=customers_in(cities) if cities is not None else None,
        owing=customers_owing() if has_balance else None,
        status=status_,
        q=q,
        registered_from=registered_from,
        registered_to=registered_to,
        limit=limit,
        offset=offset,
    )
    return CustomersOut(items=rows, total=total)


@router.get("/customers/{customer_id}")
async def customer_detail(
    customer_id: uuid.UUID, principal: CustomersView, session: DbSession, response: Response
) -> CustomerDetailOut:
    """API-221 (AS-07): profile, balance, latest trips, payments, ratings and tickets."""
    response.headers.update(NO_STORE)
    await _visible_customer(session, principal, "customers.view", customer_id)
    row = await customer_row(session, customer_id)
    if row is None:
        raise AppError(404, "NOT_FOUND", "Not found")
    trips = await trip_page(
        session,
        _cities(principal, "customers.view"),
        TripFilters(customer_id=customer_id),
        limit=20,
        offset=0,
    )
    return CustomerDetailOut(
        customer=row,
        balance_owed=MoneyOut(amount=await receivable_balance(session, customer_id)),
        trips=trips,
        payments=await payments_of(session, payer_id=customer_id, limit=20),
        ratings_given=await user_ratings(session, customer_id, received=False),
        ratings_received=await user_ratings(session, customer_id, received=True),
        tickets=await tickets_of(session, requester_id=customer_id, limit=20),
    )


async def _set_status(
    customer_id: uuid.UUID,
    body: CustomerStatusIn,
    principal: AdminPrincipal,
    session: DbSession,
    request: Request,
    *,
    suspend: bool,
) -> None:
    await _visible_customer(session, principal, "customers.suspend", customer_id)
    await set_status(
        session,
        admin_id=principal.admin_id,
        user_id=customer_id,
        suspend=suspend,
        reason=body.reason,
        ip=client_ip(request),
    )
    await session.commit()


@router.post("/customers/{customer_id}/suspend", status_code=status.HTTP_204_NO_CONTENT)
async def suspend(
    customer_id: uuid.UUID,
    body: CustomerStatusIn,
    principal: CustomersSuspend,
    session: DbSession,
    request: Request,
) -> None:
    """API-222 (FR-ADM-CUS-02): no new quotes or bookings; trips already booked continue.
    The customer is notified."""
    await _set_status(customer_id, body, principal, session, request, suspend=True)


@router.post("/customers/{customer_id}/reactivate", status_code=status.HTTP_204_NO_CONTENT)
async def reactivate(
    customer_id: uuid.UUID,
    body: CustomerStatusIn,
    principal: CustomersSuspend,
    session: DbSession,
    request: Request,
) -> None:
    """API-223."""
    await _set_status(customer_id, body, principal, session, request, suspend=False)
