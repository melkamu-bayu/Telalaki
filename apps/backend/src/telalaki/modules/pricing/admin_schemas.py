"""Admin pricing bodies (API-260…265, API-269; FR-ADM-PRC-01/02/06/07)."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from telalaki.modules.pricing.schemas import OptionOut, QuoteIn, RouteOut

Santim = Annotated[int, Field(ge=0, le=100_000_000)]  # up to 1,000,000 ETB
Reason = Annotated[str, Field(min_length=3, max_length=500)]
HandlingFlag = Literal["FRAGILE", "KEEP_UPRIGHT", "KEEP_DRY", "TWO_PERSON_LIFT"]
Code = Annotated[str, Field(min_length=1, max_length=40)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RuleIn(_In):
    vehicle_category: Code
    base_fare_santim: Santim
    included_km: Decimal = Field(default=Decimal(0), ge=0, le=1000, decimal_places=2)
    per_km_santim: Santim
    per_minute_santim: Santim = 0
    minimum_fare_santim: Santim
    included_weight_kg: int = Field(default=0, ge=0, le=100_000)
    per_extra_kg_santim: Santim = 0
    oversize_threshold_cm: int | None = Field(default=None, ge=1, le=2_000)
    oversize_item_fee_santim: Santim = 0
    handling_fees: dict[HandlingFlag, Santim] = Field(default_factory=dict)
    waiting_per_minute_santim: Santim = 0
    helper_fee_santim: Santim = 0
    floor_fee_santim: Santim = 0
    night_surcharge_bps: int = Field(default=0, ge=0, le=10_000)
    night_start: dt.time | None = None
    night_end: dt.time | None = None
    rounding_santim: int = Field(default=100, ge=1, le=10_000)


class AdjustmentIn(_In):
    service_type: Code
    adjustment_bps: int = Field(default=0, ge=-5_000, le=10_000)
    free_wait_pickup_min: int = Field(ge=0, le=240)
    free_wait_dropoff_min: int = Field(ge=0, le=240)


class RuleSetPut(_In):
    """API-262: the whole draft (rules per vehicle category, adjustments per service type)."""

    notes: str | None = Field(default=None, max_length=1_000)
    rules: list[RuleIn] = Field(max_length=50)
    adjustments: list[AdjustmentIn] = Field(max_length=50)
    reason: Reason


class RuleSetCreate(_In):
    """API-261: a draft copied from the city's active set (or its latest set)."""

    city_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=1_000)


class FeeItemIn(_In):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")
    label_en: str = Field(min_length=1, max_length=100)
    label_am: str = Field(min_length=1, max_length=100)
    amount_santim: Santim
    vehicle_categories: list[Code] | None = None  # None = every category
    service_types: list[Code] | None = None  # None = every service type
    commission_applicable: bool = True
    is_active: bool = True


class FeeItemsPut(_In):
    """API-269: the whole approved-fee catalogue of a draft."""

    items: list[FeeItemIn] = Field(max_length=100)
    reason: Reason


class PublishIn(_In):
    """API-263. ``approve_prices`` clears the placeholder flag (DOC-16 §17.4): the reason must
    reference the Owner's approval."""

    approve_prices: bool = False
    reason: Reason

    @model_validator(mode="after")
    def _approval_needs_a_real_reason(self) -> "PublishIn":
        if self.approve_prices and len(self.reason) < 15:
            raise ValueError("approving prices needs a reason citing the Owner's approval")
        return self


class CommissionIn(_In):
    vehicle_category: Code | None = None  # None = city default
    commission_bps: int = Field(ge=0, le=10_000)
    service_fee_santim: Santim = 0
    reason: Reason


class SimulateIn(QuoteIn):
    """API-264: a quote request priced with a draft and with the active set, nothing stored."""

    rule_set_id: uuid.UUID | None = None  # a DRAFT to compare with the active set


# ---------------------------------------------------------------------------- responses
class RuleOut(RuleIn):
    model_config = ConfigDict(extra="ignore")


class AdjustmentOut(AdjustmentIn):
    model_config = ConfigDict(extra="ignore")


class FeeItemOut(FeeItemIn):
    model_config = ConfigDict(extra="ignore")


class RuleSetSummaryOut(BaseModel):
    id: uuid.UUID
    city_id: uuid.UUID
    version: int
    status: str
    is_placeholder: bool
    effective_from: dt.datetime | None
    effective_to: dt.datetime | None
    notes: str | None
    created_by: uuid.UUID | None
    approved_by: uuid.UUID | None  # cleared the placeholder flag (DOC-16 §17.4)
    published_by: uuid.UUID | None
    published_at: dt.datetime | None
    created_at: dt.datetime


class RuleSetsOut(BaseModel):
    items: list[RuleSetSummaryOut]
    production: bool  # the admin shows the red banner outside production (DOC-16 §17.3)


class RuleSetOut(RuleSetSummaryOut):
    editors: list[uuid.UUID]
    approval_reason: str | None
    lock_version: int
    rules: list[RuleOut]
    adjustments: list[AdjustmentOut]
    fee_items: list[FeeItemOut]
    can_publish: bool  # this admin may publish it (permission, checker is not a maker)


class CommissionOut(BaseModel):
    id: uuid.UUID
    city_id: uuid.UUID
    vehicle_category: str | None
    commission_bps: int
    service_fee_santim: int
    effective_from: dt.datetime
    effective_to: dt.datetime | None
    created_by: uuid.UUID | None


class CommissionsOut(BaseModel):
    items: list[CommissionOut]


class SimulationOut(BaseModel):
    route: RouteOut
    active: list[OptionOut] | None  # None: the city has no active set
    active_version: int | None
    draft: list[OptionOut] | None
    draft_version: int | None


class ReferenceCategoryOut(BaseModel):
    code: str
    name_en: str | None
    active_in_city: bool
    max_helpers: int | None


class ReferenceServiceOut(BaseModel):
    code: str
    name_en: str
    offers_helpers: bool
    size_presets: list[str]
    active_in_city: bool


class ReferenceCargoOut(BaseModel):
    id: uuid.UUID
    code: str
    name_en: str


class PricingReferenceOut(BaseModel):
    vehicle_categories: list[ReferenceCategoryOut]
    service_types: list[ReferenceServiceOut]
    cargo_categories: list[ReferenceCargoOut]
