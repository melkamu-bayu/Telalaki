"""Cash confirmation by the driver (API-081)."""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse

from telalaki.core import idempotency
from telalaki.core.deps import DbSession
from telalaki.modules.bookings.api import DriverTripOut, TripSecretsDep
from telalaki.modules.identity.api import ActiveDriver
from telalaki.modules.payments import cash
from telalaki.modules.payments.schemas import CashConfirmationIn, CashMismatchOut

router = APIRouter(tags=["driver"])

NO_STORE = {"Cache-Control": "no-store"}


@router.post(
    "/driver/trips/{trip_id}/cash-confirmation",
    response_model=DriverTripOut,
    responses={202: {"model": CashMismatchOut, "description": "Different amount: to support"}},
)
async def confirm_cash(
    trip_id: uuid.UUID,
    body: CashConfirmationIn,
    principal: ActiveDriver,
    session: DbSession,
    secrets: TripSecretsDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    """The full amount completes the trip; a different amount goes to support."""
    key = idempotency.parse_key(idempotency_key)
    status, out = await cash.confirm_cash(
        session, secrets, principal.user_id, trip_id, body, key, dt.datetime.now(dt.UTC)
    )
    return JSONResponse(out, status_code=status, headers=NO_STORE)
