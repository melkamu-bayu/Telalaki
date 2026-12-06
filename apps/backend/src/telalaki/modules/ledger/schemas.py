"""Driver wallet responses (API-084/085, DS-24)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel


class MoneyOut(BaseModel):
    amount: int  # santim; for the wallet, positive = Telalaki owes the driver
    currency: str = "ETB"


class WalletOut(BaseModel):
    balance: MoneyOut
    warning_limit: MoneyOut
    blocking_limit: MoneyOut
    state: Literal["OK", "WARNING", "BLOCKED"]  # BLOCKED: cannot go online (FR-DRV-05)


class WalletEntryOut(BaseModel):
    id: uuid.UUID
    created_at: dt.datetime
    type: str
    description: str
    trip_id: uuid.UUID | None
    amount: MoneyOut  # positive = credited to the driver


class WalletEntriesOut(BaseModel):
    items: list[WalletEntryOut]
    next_cursor: str | None
