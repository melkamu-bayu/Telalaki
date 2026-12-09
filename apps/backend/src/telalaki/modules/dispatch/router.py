"""Driver availability and offers (API-072, API-074…077)."""

import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Response
from fastapi.responses import JSONResponse

from telalaki.core import idempotency
from telalaki.core.deps import DbSession
from telalaki.modules.bookings.api import (
    CancelIn,
    DriverTripOut,
    IdempotencyKey,
    TripEventIn,
    TripOut,
    TripSecretsDep,
    cancel_trip,
)
from telalaki.modules.dispatch import insights, service
from telalaki.modules.dispatch.schemas import (
    AvailabilityIn,
    AvailabilityOut,
    DeclineIn,
    EarningsOut,
    JobsOut,
    OfferOut,
    PerformanceOut,
)
from telalaki.modules.identity.api import ActiveCustomer, ActiveDriver

router = APIRouter(tags=["driver"])

NO_STORE = {"Cache-Control": "no-store"}


@router.post("/trips/{trip_id}/cancel", response_model=TripOut, tags=["trips"])
async def cancel_customer_trip(
    trip_id: uuid.UUID,
    body: CancelIn,
    principal: ActiveCustomer,
    session: DbSession,
    secrets: TripSecretsDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """Cancel until pickup (API-043, FR-CUS-15/19). After the grace period a fee applies:
    send the fee from the preview (API-042) as ``accepted_fee``."""
    key = idempotency.parse_key(idempotency_key)
    status, out = await cancel_trip(
        session, secrets, principal.user_id, trip_id, body, key, service.end_assignment
    )
    return JSONResponse(out, status_code=status, headers={"Cache-Control": "no-store"})


@router.post("/driver/availability")
async def availability(
    body: AvailabilityIn, principal: ActiveDriver, session: DbSession
) -> AvailabilityOut:
    """Go online (eligibility checked, FR-DRV-05) or offline."""
    return await service.set_availability(
        session, principal.user_id, body.online, dt.datetime.now(dt.UTC)
    )


@router.get("/driver/offers/current", response_model=OfferOut)
async def current_offer(principal: ActiveDriver, session: DbSession) -> Response:
    """The pending offer, or 204 when there is none."""
    offer = await service.current_offer(session, principal.user_id, dt.datetime.now(dt.UTC))
    if offer is None:
        return Response(status_code=204, headers=NO_STORE)
    return JSONResponse(offer.model_dump(mode="json"), headers=NO_STORE)


@router.post("/driver/offers/{offer_id}/accept", response_model=DriverTripOut)
async def accept_offer(
    offer_id: uuid.UUID,
    principal: ActiveDriver,
    session: DbSession,
    secrets: TripSecretsDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    key = idempotency.parse_key(idempotency_key)
    status, out = await service.accept(
        session, secrets, principal.user_id, offer_id, key, dt.datetime.now(dt.UTC)
    )
    return JSONResponse(out, status_code=status, headers=NO_STORE)


@router.post("/driver/offers/{offer_id}/decline", status_code=204)
async def decline_offer(
    offer_id: uuid.UUID, body: DeclineIn, principal: ActiveDriver, session: DbSession
) -> None:
    await service.decline(session, principal.user_id, offer_id, body, dt.datetime.now(dt.UTC))


@router.get("/driver/trips/active", response_model=DriverTripOut)
async def active_trip(
    principal: ActiveDriver, session: DbSession, secrets: TripSecretsDep
) -> Response:
    """The trip the driver is on, or 204 (API-077)."""
    trip = await service.active_trip(session, secrets, principal.user_id)
    if trip is None:
        return Response(status_code=204, headers=NO_STORE)
    return JSONResponse(trip.model_dump(mode="json"), headers=NO_STORE)


@router.get("/driver/trips/{trip_id}")
async def get_trip(
    trip_id: uuid.UUID,
    principal: ActiveDriver,
    session: DbSession,
    secrets: TripSecretsDep,
    response: Response,
) -> DriverTripOut:
    """Trip detail for its driver (API-079)."""
    response.headers.update(NO_STORE)
    return await service.driver_trip(session, secrets, principal.user_id, trip_id)


@router.post("/driver/trips/{trip_id}/events", response_model=DriverTripOut)
async def trip_event(
    trip_id: uuid.UUID,
    body: TripEventIn,
    principal: ActiveDriver,
    session: DbSession,
    secrets: TripSecretsDep,
) -> Response:
    """Progress the trip (API-080). 204 after a cancellation: the trip is no longer yours."""
    view = await service.trip_event(
        session, secrets, principal.user_id, trip_id, body, dt.datetime.now(dt.UTC)
    )
    if view is None:
        return Response(status_code=204, headers=NO_STORE)
    return JSONResponse(view.model_dump(mode="json"), headers=NO_STORE)


@router.get("/driver/trips")
async def job_history(
    principal: ActiveDriver,
    session: DbSession,
    response: Response,
    outcome: Annotated[Literal["completed", "cancelled"] | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> JobsOut:
    """Jobs the driver took, newest first (API-078, FR-DRV-20)."""
    response.headers.update(NO_STORE)
    return await insights.jobs(session, principal.user_id, outcome, cursor, limit)


@router.get("/driver/earnings")
async def earnings(
    principal: ActiveDriver,
    session: DbSession,
    response: Response,
    period: Annotated[Literal["today", "week", "custom"], Query()] = "today",
    from_date: Annotated[dt.date | None, Query(alias="from")] = None,
    to_date: Annotated[dt.date | None, Query(alias="to")] = None,
) -> EarningsOut:
    """Earnings by period with the per-trip breakdown (API-083, FR-DRV-17)."""
    response.headers.update(NO_STORE)
    return await insights.earnings(
        session, principal.user_id, period, from_date, to_date, dt.datetime.now(dt.UTC)
    )


@router.get("/driver/performance")
async def performance(
    principal: ActiveDriver, session: DbSession, response: Response
) -> PerformanceOut:
    """Ratings and 30-day KPIs with DOC-15 §19 flags (API-092)."""
    response.headers.update(NO_STORE)
    return await insights.performance(session, principal.user_id, dt.datetime.now(dt.UTC))
