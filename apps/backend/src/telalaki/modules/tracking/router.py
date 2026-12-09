"""Driver location upload (API-073), the customer's live location (API-045), the receiver's
tracking page (API-055) and the admin GPS replay (API-252)."""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from telalaki.core.deps import DbSession, RedisDep, client_ip
from telalaki.core.errors import AppError
from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.identity.api import ActiveDriver, CustomerPrincipal
from telalaki.modules.tracking import views
from telalaki.modules.tracking.schemas import (
    LocationsIn,
    LocationsOut,
    PublicTrackOut,
    TripLocationOut,
    TripTrackOut,
)
from telalaki.modules.tracking.stream import record_locations

router = APIRouter(tags=["driver"])
admin_router = APIRouter(prefix="/v1/admin", tags=["admin-trips"])

BATCHES_PER_MINUTE = Limit("location.driver.1m", 12, 60)  # DOC-10 §9
PUBLIC_TRACK_PER_MINUTE = Limit("track.public.ip.1m", 30, 60)  # [BASELINE]
NO_STORE = {"Cache-Control": "no-store"}


async def _limit(redis: RedisDep, limit: Limit, key: str, title: str) -> None:
    try:
        decision = await RateLimiter(redis).hit([(limit, key)])
    except RateLimitUnavailableError as exc:
        raise AppError(503, "SERVICE_UNAVAILABLE", "Service temporarily unavailable") from exc
    if not decision.allowed:
        raise AppError(
            429,
            "RATE_LIMITED",
            title,
            extra={"retry_after": decision.retry_after_s},
            headers={"Retry-After": str(decision.retry_after_s)},
        )


@router.post("/driver/locations", status_code=202)
async def upload_locations(
    body: LocationsIn, principal: ActiveDriver, session: DbSession, redis: RedisDep
) -> LocationsOut:
    """Batch upload (also the heartbeat while online); the newest usable point is kept and,
    on a trip, every usable point joins the trip's track."""
    await _limit(redis, BATCHES_PER_MINUTE, str(principal.user_id), "Too many location uploads")
    now = dt.datetime.now(dt.UTC)
    result = await record_locations(session, redis, principal.user_id, body.points, now)
    return LocationsOut(accepted=result.accepted, received_at=now)


@router.get("/trips/{trip_id}/location", tags=["trips"])
async def trip_location(
    trip_id: uuid.UUID, principal: CustomerPrincipal, session: DbSession, response: Response
) -> TripLocationOut:
    """The driver's latest position and ETA; the REST fallback for the live map (API-045)."""
    response.headers.update(NO_STORE)
    return await views.customer_location(
        session, principal.user_id, trip_id, dt.datetime.now(dt.UTC)
    )


@router.get("/public/track/{token}", tags=["public"])
async def public_track(
    token: str, session: DbSession, redis: RedisDep, request: Request, response: Response
) -> PublicTrackOut:
    """The receiver's tracking page (API-055, FR-CUS-30): no login, no customer data; the
    link stops working 1 h after the trip ends."""
    await _limit(
        redis, PUBLIC_TRACK_PER_MINUTE, client_ip(request) or "unknown", "Too many requests"
    )
    response.headers.update(
        NO_STORE | {"Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"}
    )
    return await views.public_track(session, token, dt.datetime.now(dt.UTC))


@admin_router.get("/trips/{trip_id}/track")
async def trip_track(
    trip_id: uuid.UUID,
    principal: Annotated[AdminPrincipal, Depends(require("trips.view"))],
    session: DbSession,
    response: Response,
) -> TripTrackOut:
    """GPS track replay (API-252, FR-ADM-TRP-01), thinned to 5,000 points."""
    response.headers.update(NO_STORE)
    return await views.admin_track(session, principal, trip_id)
