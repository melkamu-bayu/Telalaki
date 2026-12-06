"""Driver wallet (API-084/085, FR-DRV-18). Top-ups (API-086) need a payment provider."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from telalaki.core.deps import DbSession
from telalaki.modules.identity.api import ActiveDriver
from telalaki.modules.ledger import service
from telalaki.modules.ledger.schemas import MoneyOut, WalletEntriesOut, WalletEntryOut, WalletOut

router = APIRouter(tags=["driver"])

NO_STORE = {"Cache-Control": "no-store"}


@router.get("/driver/wallet")
async def wallet(principal: ActiveDriver, session: DbSession, response: Response) -> WalletOut:
    response.headers.update(NO_STORE)
    limits = await service.wallet_limits(session)
    balance = await service.wallet_balance(session, principal.user_id)
    return WalletOut(
        balance=MoneyOut(amount=balance),
        warning_limit=MoneyOut(amount=limits.warning_santim),
        blocking_limit=MoneyOut(amount=limits.blocking_santim),
        state=service.wallet_state(balance, limits),
    )


@router.get("/driver/wallet/entries")
async def wallet_entries(
    principal: ActiveDriver,
    session: DbSession,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> WalletEntriesOut:
    response.headers.update(NO_STORE)
    lines, next_cursor = await service.wallet_lines(session, principal.user_id, cursor, limit)
    return WalletEntriesOut(
        items=[
            WalletEntryOut(
                id=line.id,
                created_at=line.created_at,
                type=line.tx_type,
                description=line.description,
                trip_id=line.trip_id,
                amount=MoneyOut(amount=line.amount_santim),
            )
            for line in lines
        ],
        next_cursor=next_cursor,
    )
