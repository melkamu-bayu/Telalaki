"""Driver payout methods and payouts (API-087…091, FR-DRV-18/19)."""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Request, Response, status
from fastapi.responses import JSONResponse

from telalaki.core import idempotency
from telalaki.core.deps import DbSession, client_ip
from telalaki.modules.identity.api import (
    ActiveDriver,
    IdentityServiceDep,
    OtpChallengeOut,
    confirm_action_code,
    send_action_code,
)
from telalaki.modules.ledger import payouts
from telalaki.modules.ledger.directory import FinanceDirectoryDep
from telalaki.modules.ledger.payout_models import Payout, PayoutMethod
from telalaki.modules.ledger.payout_schemas import (
    PayableOut,
    PayoutMethodIn,
    PayoutMethodOut,
    PayoutMethodsOut,
    PayoutOut,
    PayoutRequestIn,
    PayoutsOut,
)
from telalaki.modules.ledger.payout_vault import PayoutVaultDep
from telalaki.modules.ledger.schemas import MoneyOut

router = APIRouter(tags=["driver"])
NO_STORE = {"Cache-Control": "no-store"}
PURPOSE = "PAYOUT_METHOD_CHANGE"
ENDPOINT_PAYOUT = "POST /v1/driver/payouts"


def method_out(m: PayoutMethod) -> PayoutMethodOut:
    return PayoutMethodOut(
        id=m.id, method_type=m.method_type, bank_code=m.bank_code,
        account_name=m.account_name, account_last4=m.account_last4, is_default=m.is_default,
        usable_from=m.usable_from, created_at=m.created_at,
    )  # fmt: skip


def payout_out(p: Payout, m: PayoutMethod) -> PayoutOut:
    return PayoutOut(
        id=p.id, amount=MoneyOut(amount=p.amount_santim), status=p.status,
        requested_by=p.requested_by, method=method_out(m), batch_id=p.batch_id,
        provider_reference=p.provider_reference, failure_reason=p.failure_reason,
        processed_at=p.processed_at, created_at=p.created_at,
    )  # fmt: skip


@router.get("/driver/payout-methods")
async def list_methods(
    principal: ActiveDriver, session: DbSession, response: Response
) -> PayoutMethodsOut:
    """API-087: masked (last four digits)."""
    response.headers.update(NO_STORE)
    return PayoutMethodsOut(
        items=[method_out(m) for m in await payouts.methods_of(session, principal.user_id)]
    )


@router.post("/driver/payout-methods/otp", status_code=status.HTTP_202_ACCEPTED)
async def method_otp(
    principal: ActiveDriver,
    session: DbSession,
    service: IdentityServiceDep,
    request: Request,
    x_device_id: Annotated[str | None, Header(max_length=64)] = None,
) -> OtpChallengeOut:
    """Sends the code that confirms a new payout method to the driver's phone."""
    return await send_action_code(
        service, session, principal, PURPOSE, client_ip(request), x_device_id
    )


@router.post("/driver/payout-methods", status_code=status.HTTP_201_CREATED)
async def add_method(
    body: PayoutMethodIn,
    principal: ActiveDriver,
    session: DbSession,
    service: IdentityServiceDep,
    vault: PayoutVaultDep,
    request: Request,
) -> PayoutMethodOut:
    """API-088 (FR-DRV-19): needs the OTP; usable after the cooling period (24 h)."""
    await confirm_action_code(
        service, session, principal, PURPOSE, body.challenge_id, body.code, client_ip(request)
    )
    method = await payouts.add_method(
        session,
        vault,
        principal.user_id,
        payouts.NewMethod(
            body.method_type,
            body.bank_code,
            body.account_name,
            body.account_number,
            body.make_default,
        ),
        dt.datetime.now(dt.UTC),
    )
    await session.commit()
    return method_out(method)


@router.delete("/driver/payout-methods/{method_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_method(method_id: uuid.UUID, principal: ActiveDriver, session: DbSession) -> None:
    """API-089."""
    await payouts.remove_method(session, principal.user_id, method_id)
    await session.commit()


async def _payable(
    session: DbSession, directory: FinanceDirectoryDep, driver_id: uuid.UUID
) -> tuple[int, PayableOut]:
    held = (await directory.held_earnings(session, [driver_id])).get(driver_id, 0)
    state = await payouts.payable(session, driver_id, held, dt.datetime.now(dt.UTC))
    reason = None
    if state.method is None:
        reason = "PAYOUT_METHOD_REQUIRED"
    elif not state.method_ready:
        reason = "PAYOUT_METHOD_COOLING"
    elif state.requests_left_today == 0:
        reason = "PAYOUT_LIMIT_REACHED"
    elif state.payable < state.minimum:
        reason = "BELOW_MINIMUM"
    return held, PayableOut(
        balance=MoneyOut(amount=state.balance), held=MoneyOut(amount=state.held),
        payable=MoneyOut(amount=state.payable), minimum=MoneyOut(amount=state.minimum),
        can_request=reason is None, reason=reason,
    )  # fmt: skip


@router.get("/driver/payouts")
async def list_payouts(
    principal: ActiveDriver,
    session: DbSession,
    directory: FinanceDirectoryDep,
    response: Response,
) -> PayoutsOut:
    """API-090: what can be paid out now, and the latest payouts."""
    response.headers.update(NO_STORE)
    _, state = await _payable(session, directory, principal.user_id)
    rows = await payouts.driver_payouts(session, principal.user_id, 50)
    return PayoutsOut(payable=state, items=[payout_out(p, m) for p, m in rows])


@router.post("/driver/payouts", status_code=status.HTTP_201_CREATED)
async def request_payout(
    body: PayoutRequestIn,
    principal: ActiveDriver,
    session: DbSession,
    directory: FinanceDirectoryDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    """API-091 (DOC-16 §10): at least the minimum (500 ETB), once a day; paid with the next
    payout batch."""
    key = idempotency.parse_key(idempotency_key)
    replay = await idempotency.claim(
        session, user_id=principal.user_id, endpoint=ENDPOINT_PAYOUT, key=key,
        body_hash=idempotency.request_hash(body.model_dump(mode="json")),
    )  # fmt: skip
    if replay is not None:
        await session.rollback()
        return JSONResponse(replay.body, status_code=replay.status, headers=NO_STORE)
    held, _ = await _payable(session, directory, principal.user_id)
    payout = await payouts.request_payout(
        session, principal.user_id, body.amount, held, dt.datetime.now(dt.UTC)
    )
    method = await session.get(PayoutMethod, payout.payout_method_id)
    assert method is not None
    await session.refresh(payout)
    out = payout_out(payout, method).model_dump(mode="json")
    await idempotency.store(
        session, user_id=principal.user_id, endpoint=ENDPOINT_PAYOUT, key=key, status=201,
        body=out,
    )  # fmt: skip
    await session.commit()
    return JSONResponse(out, status_code=201, headers=NO_STORE)
