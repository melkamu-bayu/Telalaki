"""Payout methods, payouts, batches and adjustments (API-087…091, API-277…284)."""

import datetime as dt
import re
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from telalaki.core.names import clean_person_name
from telalaki.core.phone import InvalidPhoneError, normalize_et_mobile
from telalaki.modules.ledger.schemas import MoneyOut

WALLETS = ("TELEBIRR", "CBE_BIRR", "MPESA")
BANK_ACCOUNT_NUMBER = re.compile(r"^[0-9]{8,20}$")


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PayoutMethodIn(_In):
    """API-088. Wallets take the Ethiopian mobile number; bank accounts a bank code and
    8-20 digits. Confirm with the OTP sent by API-088's ``/otp``."""

    challenge_id: uuid.UUID
    code: str = Field(pattern=r"^[0-9]{6}$")
    method_type: Literal["BANK_ACCOUNT", "TELEBIRR", "CBE_BIRR", "MPESA"]
    bank_code: str | None = Field(default=None, pattern=r"^[A-Z0-9_]{2,20}$")
    account_name: str = Field(min_length=2, max_length=120)
    account_number: str = Field(min_length=6, max_length=24)
    make_default: bool = False

    @model_validator(mode="after")
    def _account(self) -> "PayoutMethodIn":
        self.account_name = clean_person_name(self.account_name)
        number = self.account_number.replace(" ", "")
        if self.method_type == "BANK_ACCOUNT":
            if self.bank_code is None:
                raise ValueError("bank_code is required for a bank account")
            if not BANK_ACCOUNT_NUMBER.match(number):
                raise ValueError("A bank account number has 8 to 20 digits")
        else:
            if self.bank_code is not None:
                raise ValueError("bank_code is only for bank accounts")
            try:
                number = normalize_et_mobile(number)
            except InvalidPhoneError as exc:
                raise ValueError("Enter the wallet's Ethiopian mobile number") from exc
        self.account_number = number
        return self


class PayoutMethodOut(BaseModel):
    id: uuid.UUID
    method_type: str
    bank_code: str | None
    account_name: str
    account_last4: str
    is_default: bool
    usable_from: dt.datetime
    created_at: dt.datetime


class PayoutMethodsOut(BaseModel):
    items: list[PayoutMethodOut]


class PayoutRequestIn(_In):
    amount: int | None = Field(default=None, ge=1, le=1_000_000_000)  # santim; all if omitted


class PayoutOut(BaseModel):
    id: uuid.UUID
    amount: MoneyOut
    status: str
    requested_by: str
    method: PayoutMethodOut
    batch_id: uuid.UUID | None
    provider_reference: str | None
    failure_reason: str | None
    processed_at: dt.datetime | None
    created_at: dt.datetime


class PayableOut(BaseModel):
    balance: MoneyOut
    held: MoneyOut  # earnings on trips with an open incident
    payable: MoneyOut
    minimum: MoneyOut
    can_request: bool
    reason: str | None  # why not, when ``can_request`` is false


class PayoutsOut(BaseModel):
    payable: PayableOut
    items: list[PayoutOut]


# --------------------------------------------------------------------------- finance
class AdminPayoutOut(PayoutOut):
    driver_id: uuid.UUID
    driver_name: str | None


class BatchOut(BaseModel):
    id: uuid.UUID
    period_start: dt.date
    period_end: dt.date
    status: str
    total: MoneyOut
    payout_count: int
    created_by: uuid.UUID | None  # None: the weekly job
    approved_by: uuid.UUID | None
    approved_at: dt.datetime | None
    executed_by: uuid.UUID | None
    executed_at: dt.datetime | None
    execution_method: str | None
    created_at: dt.datetime


class BatchDetailOut(BatchOut):
    payouts: list[AdminPayoutOut]


class BatchesOut(BaseModel):
    items: list[BatchOut]
    total: int


class PayoutResultIn(_In):
    """What the bank did with one payout of an executing batch."""

    outcome: Literal["SUCCEEDED", "FAILED"]
    bank_reference: str | None = Field(default=None, min_length=3, max_length=64)
    failure_reason: str | None = Field(default=None, min_length=3, max_length=300)

    @model_validator(mode="after")
    def _detail(self) -> "PayoutResultIn":
        if self.outcome == "SUCCEEDED" and not self.bank_reference:
            raise ValueError("bank_reference is required for a successful payout")
        if self.outcome == "FAILED" and not self.failure_reason:
            raise ValueError("failure_reason is required for a failed payout")
        return self


class BatchCancelIn(_In):
    reason: str = Field(min_length=5, max_length=300)


class AdjustmentIn(_In):
    """API-278: ``amount`` is in the user's favour when positive (credit a driver's wallet,
    or reduce what a customer owes), against them when negative."""

    account_type: Literal["DRIVER_WALLET", "CUSTOMER_RECEIVABLE"]
    user_id: uuid.UUID
    amount: int = Field(ge=-100_000_000, le=100_000_000)  # santim, not 0
    reason: str = Field(min_length=10, max_length=500)
    trip_id: uuid.UUID | None = None
    ticket_id: uuid.UUID | None = None


class DecisionIn(_In):
    note: str | None = Field(default=None, min_length=3, max_length=300)


class AdjustmentOut(BaseModel):
    id: uuid.UUID
    account_type: str
    user_id: uuid.UUID
    amount: int
    reason: str
    trip_id: uuid.UUID | None
    ticket_id: uuid.UUID | None
    status: str
    requested_by: uuid.UUID
    decided_by: uuid.UUID | None
    decided_at: dt.datetime | None
    decision_note: str | None
    transaction_id: uuid.UUID | None
    created_at: dt.datetime


class AdjustmentsOut(BaseModel):
    items: list[AdjustmentOut]
    total: int


class StatementLineOut(BaseModel):
    entry_id: uuid.UUID
    transaction_id: uuid.UUID
    created_at: dt.datetime
    type: str
    description: str
    trip_id: uuid.UUID | None
    payout_id: uuid.UUID | None
    amount: int  # santim; positive = debit


class StatementOut(BaseModel):
    account_id: uuid.UUID
    account_type: str
    owner_user_id: uuid.UUID | None
    balance: int  # ledger sign: positive = debit balance
    items: list[StatementLineOut]
    next_cursor: str | None
