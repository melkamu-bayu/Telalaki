"""Driver location upload (API-073)."""

import datetime as dt

from fastapi import APIRouter

from telalaki.core.deps import DbSession, RedisDep
from telalaki.core.errors import AppError
from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError
from telalaki.modules.identity.api import ActiveDriver
from telalaki.modules.tracking import service
from telalaki.modules.tracking.schemas import LocationsIn, LocationsOut

router = APIRouter(tags=["driver"])

BATCHES_PER_MINUTE = Limit("location.driver.1m", 12, 60)  # DOC-10 §9


@router.post("/driver/locations", status_code=202)
async def upload_locations(
    body: LocationsIn, principal: ActiveDriver, session: DbSession, redis: RedisDep
) -> LocationsOut:
    """Batch upload (also the heartbeat while online); the newest usable point is kept."""
    try:
        decision = await RateLimiter(redis).hit([(BATCHES_PER_MINUTE, str(principal.user_id))])
    except RateLimitUnavailableError as exc:
        raise AppError(503, "SERVICE_UNAVAILABLE", "Service temporarily unavailable") from exc
    if not decision.allowed:
        raise AppError(
            429,
            "RATE_LIMITED",
            "Too many location uploads",
            extra={"retry_after": decision.retry_after_s},
            headers={"Retry-After": str(decision.retry_after_s)},
        )
    now = dt.datetime.now(dt.UTC)
    accepted = await service.ingest(session, principal.user_id, body.points, now)
    await session.commit()
    return LocationsOut(accepted=accepted, received_at=now)
