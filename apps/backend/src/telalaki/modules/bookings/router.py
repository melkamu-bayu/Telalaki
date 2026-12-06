"""Customer booking endpoints (API-039…041, API-043)."""

import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Response
from fastapi.responses import JSONResponse

from telalaki.core import idempotency
from telalaki.core.deps import DbSession
from telalaki.modules.bookings import service
from telalaki.modules.bookings.codes import TripSecretsDep
from telalaki.modules.bookings.schemas import (
    CancelIn,
    RatingIn,
    RatingOut,
    TripCreate,
    TripOut,
    TripsOut,
)
from telalaki.modules.identity.api import ActiveCustomer, ActiveDriver
from telalaki.modules.media.api import MediaStaticDep

router = APIRouter(tags=["trips"])

IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]
NO_STORE = {"Cache-Control": "no-store"}


@router.post("/trips", status_code=201, response_model=TripOut)
async def create_trip(
    body: TripCreate,
    principal: ActiveCustomer,
    session: DbSession,
    secrets: TripSecretsDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """Book the chosen quote; the trip starts in SEARCHING (FR-CUS-13, FR-CUS-14)."""
    key = idempotency.parse_key(idempotency_key)
    status, out = await service.create_trip(session, secrets, principal.user_id, body, key)
    return JSONResponse(out, status_code=status, headers=NO_STORE)


@router.get("/trips")
async def list_trips(
    principal: ActiveCustomer,
    session: DbSession,
    response: Response,
    status: Annotated[Literal["active", "completed", "cancelled"] | None, Query()] = None,
    order_reference: Annotated[str | None, Query(max_length=64)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = service.PAGE_SIZE,
) -> TripsOut:
    response.headers.update(NO_STORE)
    return await service.list_trips(
        session,
        principal.user_id,
        filter_=status,
        order_reference=order_reference,
        cursor=cursor,
        limit=limit,
    )


@router.get("/trips/{trip_id}")
async def get_trip(
    trip_id: uuid.UUID,
    principal: ActiveCustomer,
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    response: Response,
) -> TripOut:
    response.headers.update(NO_STORE)
    return await service.get_trip(session, secrets, static, principal.user_id, trip_id)


@router.post("/trips/{trip_id}/cancel", response_model=TripOut)
async def cancel_trip(
    trip_id: uuid.UUID,
    body: CancelIn,
    principal: ActiveCustomer,
    session: DbSession,
    secrets: TripSecretsDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """Free cancellation while searching (FR-CUS-15)."""
    key = idempotency.parse_key(idempotency_key)
    status, out = await service.cancel_trip(session, secrets, principal.user_id, trip_id, body, key)
    return JSONResponse(out, status_code=status, headers=NO_STORE)


@router.post("/trips/{trip_id}/rating", status_code=201)
async def rate_driver(
    trip_id: uuid.UUID, body: RatingIn, principal: ActiveCustomer, session: DbSession
) -> RatingOut:
    """Rate the driver within 7 days of completion; once per trip (API-049, FR-CUS-23)."""
    return await service.rate_trip(
        session,
        rater_role="CUSTOMER",
        rater_id=principal.user_id,
        trip_id=trip_id,
        body=body,
        now=dt.datetime.now(dt.UTC),
    )


@router.post("/driver/trips/{trip_id}/rating", status_code=201, tags=["driver"])
async def rate_customer(
    trip_id: uuid.UUID, body: RatingIn, principal: ActiveDriver, session: DbSession
) -> RatingOut:
    """Rate the customer after the trip (API-082, FR-DRV-20)."""
    return await service.rate_trip(
        session,
        rater_role="DRIVER",
        rater_id=principal.user_id,
        trip_id=trip_id,
        body=body,
        now=dt.datetime.now(dt.UTC),
    )
