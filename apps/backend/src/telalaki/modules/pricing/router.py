"""Customer quote endpoint (API-037)."""

from fastapi import APIRouter, Response

from telalaki.core.deps import DbSession, RedisDep, SettingsDep
from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError
from telalaki.modules.identity.api import ActiveCustomer
from telalaki.modules.pricing import errors
from telalaki.modules.pricing.quoting import create_quotes
from telalaki.modules.pricing.schemas import QuoteIn, QuotesOut

router = APIRouter(tags=["quotes"])

QUOTES_PER_MINUTE = Limit("quote.user.1m", 20, 60)  # DOC-10 §9


@router.post("/quotes")
async def quote(
    body: QuoteIn,
    principal: ActiveCustomer,
    session: DbSession,
    redis: RedisDep,
    settings: SettingsDep,
    response: Response,
) -> QuotesOut:
    """Price the goods for every active vehicle category that can carry them."""
    response.headers["Cache-Control"] = "no-store"
    try:
        decision = await RateLimiter(redis).hit([(QUOTES_PER_MINUTE, str(principal.user_id))])
    except RateLimitUnavailableError as exc:
        raise errors.service_unavailable() from exc
    if not decision.allowed:
        raise errors.rate_limited(decision.retry_after_s)
    return await create_quotes(session, principal.user_id, body, production=settings.is_production)
