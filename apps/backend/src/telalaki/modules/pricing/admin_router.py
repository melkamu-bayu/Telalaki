"""Admin pricing endpoints (API-260…265, API-269) under /v1/admin/pricing."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from telalaki.core.deps import DbSession, SettingsDep, client_ip
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.pricing import admin
from telalaki.modules.pricing.admin_schemas import (
    CommissionIn,
    CommissionOut,
    CommissionsOut,
    FeeItemsPut,
    PricingReferenceOut,
    PublishIn,
    RuleSetCreate,
    RuleSetOut,
    RuleSetPut,
    RuleSetsOut,
    SimulateIn,
    SimulationOut,
)

router = APIRouter(prefix="/v1/admin/pricing", tags=["admin-pricing"])

View = Annotated[AdminPrincipal, Depends(require(admin.VIEW))]
Edit = Annotated[AdminPrincipal, Depends(require(admin.EDIT))]
Approve = Annotated[AdminPrincipal, Depends(require(admin.APPROVE))]
IfMatch = Annotated[str | None, Header(alias="If-Match", max_length=200)]


def _tagged(response: Response, result: tuple[RuleSetOut, str]) -> RuleSetOut:
    out, tag = result
    response.headers["ETag"] = tag
    response.headers["Cache-Control"] = "no-store"
    return out


@router.get("/rule-sets")
async def list_rule_sets(
    principal: View,
    session: DbSession,
    settings: SettingsDep,
    city_id: Annotated[uuid.UUID | None, Query()] = None,
) -> RuleSetsOut:
    """API-260."""
    return await admin.list_rule_sets(session, principal, city_id, settings.is_production)


@router.post("/rule-sets", status_code=status.HTTP_201_CREATED)
async def create_rule_set(
    body: RuleSetCreate, principal: Edit, session: DbSession, request: Request, response: Response
) -> RuleSetOut:
    """API-261: a draft copied from the active set."""
    return _tagged(response, await admin.create_draft(session, principal, body, client_ip(request)))


@router.get("/rule-sets/{rule_set_id}")
async def get_rule_set(
    rule_set_id: uuid.UUID, principal: View, session: DbSession, response: Response
) -> RuleSetOut:
    return _tagged(response, await admin.get_rule_set(session, principal, rule_set_id))


@router.put("/rule-sets/{rule_set_id}")
async def put_rule_set(
    rule_set_id: uuid.UUID,
    body: RuleSetPut,
    principal: Edit,
    session: DbSession,
    request: Request,
    response: Response,
    if_match: IfMatch = None,
) -> RuleSetOut:
    """API-262 (If-Match)."""
    result = await admin.put_rule_set(
        session, principal, rule_set_id, body, if_match, client_ip(request)
    )
    return _tagged(response, result)


@router.put("/rule-sets/{rule_set_id}/fee-items")
async def put_fee_items(
    rule_set_id: uuid.UUID,
    body: FeeItemsPut,
    principal: Edit,
    session: DbSession,
    request: Request,
    response: Response,
    if_match: IfMatch = None,
) -> RuleSetOut:
    """API-269 (If-Match)."""
    result = await admin.put_fee_items(
        session, principal, rule_set_id, body, if_match, client_ip(request)
    )
    return _tagged(response, result)


@router.post("/rule-sets/{rule_set_id}/publish")
async def publish(
    rule_set_id: uuid.UUID,
    body: PublishIn,
    principal: Approve,
    session: DbSession,
    settings: SettingsDep,
    request: Request,
    response: Response,
    if_match: IfMatch = None,
) -> RuleSetOut:
    """API-263: checker is not a maker; placeholder sets refused in production."""
    result = await admin.publish(
        session, principal, rule_set_id, body, if_match,
        production=settings.is_production, ip=client_ip(request),
    )  # fmt: skip
    return _tagged(response, result)


@router.post("/simulate")
async def simulate(body: SimulateIn, principal: View, session: DbSession) -> SimulationOut:
    """API-264."""
    return await admin.simulate(session, principal, body)


@router.get("/commission-rules")
async def list_commissions(
    principal: View, session: DbSession, city_id: Annotated[uuid.UUID, Query()]
) -> CommissionsOut:
    """API-265."""
    return await admin.list_commissions(session, principal, city_id)


@router.post("/commission-rules", status_code=status.HTTP_201_CREATED)
async def add_commission(
    body: CommissionIn,
    principal: Approve,
    session: DbSession,
    request: Request,
    city_id: Annotated[uuid.UUID, Query()],
) -> CommissionOut:
    """API-265."""
    return await admin.add_commission(session, principal, city_id, body, client_ip(request))


@router.get("/reference")
async def pricing_reference(
    principal: View, session: DbSession, city_id: Annotated[uuid.UUID, Query()]
) -> PricingReferenceOut:
    """Vehicle categories, service types and bookable cargo for the pricing screens."""
    return await admin.reference(session, principal, city_id)
