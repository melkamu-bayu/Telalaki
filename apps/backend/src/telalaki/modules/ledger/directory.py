"""What the ledger needs to know from modules that depend on it (wired by the entrypoints,
like identity's ProfileDirectory): earnings on hold and who is a driver or a customer."""

import uuid
from typing import Annotated, Protocol

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


class FinanceDirectory(Protocol):
    async def held_earnings(
        self, session: AsyncSession, driver_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, int]:
        """Earnings on trips with an open incident, per driver (DOC-16 §10 holds)."""
        ...

    async def is_driver(self, session: AsyncSession, user_id: uuid.UUID) -> bool: ...

    async def is_customer(self, session: AsyncSession, user_id: uuid.UUID) -> bool: ...


class FinanceDirectoryMissingError(RuntimeError):
    pass


def finance_directory(request: Request) -> FinanceDirectory:
    directory: FinanceDirectory | None = getattr(request.app.state, "finance_directory", None)
    if directory is None:
        raise FinanceDirectoryMissingError("app.state.finance_directory is not set")
    return directory


FinanceDirectoryDep = Annotated[FinanceDirectory, Depends(finance_directory)]
