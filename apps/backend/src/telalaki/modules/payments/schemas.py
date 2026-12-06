"""Cash confirmation (API-081, FR-DRV-15, DS-19)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MoneyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int = Field(gt=0, le=100_000_000)  # santim
    currency: Literal["ETB"] = "ETB"


class CashConfirmationIn(BaseModel):
    """The amount the driver received. A different amount needs a note and goes to support."""

    model_config = ConfigDict(extra="forbid")
    amount: MoneyIn
    note: str | None = Field(default=None, min_length=3, max_length=300)


class MoneyOut(BaseModel):
    amount: int
    currency: str = "ETB"


class CashMismatchOut(BaseModel):
    status: Literal["UNDER_REVIEW"] = "UNDER_REVIEW"
    expected: MoneyOut
    reported: MoneyOut
