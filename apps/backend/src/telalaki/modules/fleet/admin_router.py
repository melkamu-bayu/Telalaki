"""Admin catalog settings (API-292, API-293, API-298, API-299), permission ``config.catalog``.

Definitions apply to every city, so changing them needs a grant without a city limit; a
city-scoped grant may only switch categories and service types on or off in its cities.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

from telalaki.core.deps import DbSession, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.catalog import api as catalog
from telalaki.modules.fleet import admin
from telalaki.modules.fleet.admin_schemas import (
    FitMatrixIn,
    FitMatrixOut,
    VehicleCategoriesAdminOut,
    VehicleCategoryAdminOut,
    VehicleCategoryIn,
    VehicleCategoryPatch,
)

router = APIRouter(prefix="/v1/admin", tags=["admin-catalog"])

PERMISSION = "config.catalog"
Catalog = Annotated[AdminPrincipal, Depends(require(PERMISSION))]


def _forbidden() -> AppError:
    return AppError(403, "FORBIDDEN", "Not allowed for your role or city")


def _check_scope(principal: AdminPrincipal, body: BaseModel | None) -> None:
    """Unscoped grant: anything. City-scoped grant: only ``cities`` (and ``reason``) for
    cities it covers."""
    if principal.permissions.get(PERMISSION) is None:
        return
    fields = set(body.model_fields_set) if body is not None else {"definition"}
    if fields - {"cities", "reason"}:
        raise _forbidden()
    cities: dict[uuid.UUID, bool] = getattr(body, "cities", None) or {}
    if not all(principal.allows(PERMISSION, city) for city in cities):
        raise _forbidden()


# --------------------------------------------------------------- vehicle categories
@router.get("/vehicle-categories")
async def list_vehicle_categories(_: Catalog, session: DbSession) -> VehicleCategoriesAdminOut:
    """API-292, inactive categories included."""
    return await admin.list_categories(session)


@router.post("/vehicle-categories", status_code=status.HTTP_201_CREATED)
async def create_vehicle_category(
    body: VehicleCategoryIn, principal: Catalog, session: DbSession, request: Request
) -> VehicleCategoryAdminOut:
    _check_scope(principal, None)
    return await admin.create_category(session, principal.admin_id, body, client_ip(request))


@router.patch("/vehicle-categories/{category_id}")
async def update_vehicle_category(
    category_id: uuid.UUID,
    body: VehicleCategoryPatch,
    principal: Catalog,
    session: DbSession,
    request: Request,
) -> VehicleCategoryAdminOut:
    _check_scope(principal, body)
    return await admin.update_category(
        session, principal.admin_id, category_id, body, client_ip(request)
    )


# ---------------------------------------------------------------- cargo categories
@router.get("/cargo-categories")
async def list_cargo_categories(_: Catalog, session: DbSession) -> catalog.CargoCategoriesAdminOut:
    """API-293, prohibited and inactive categories included."""
    return await catalog.list_cargo(session)


@router.post("/cargo-categories", status_code=status.HTTP_201_CREATED)
async def create_cargo_category(
    body: catalog.CargoCategoryIn, principal: Catalog, session: DbSession, request: Request
) -> catalog.CargoCategoryAdminOut:
    _check_scope(principal, None)
    return await catalog.create_cargo(session, principal.admin_id, body, client_ip(request))


@router.patch("/cargo-categories/{category_id}")
async def update_cargo_category(
    category_id: uuid.UUID,
    body: catalog.CargoCategoryPatch,
    principal: Catalog,
    session: DbSession,
    request: Request,
) -> catalog.CargoCategoryAdminOut:
    _check_scope(principal, None)  # cargo categories have no per-city switch
    return await catalog.update_cargo(
        session, principal.admin_id, category_id, body, client_ip(request)
    )


# ------------------------------------------------------------------- service types
@router.get("/service-types")
async def list_service_types(_: Catalog, session: DbSession) -> catalog.ServiceTypesAdminOut:
    """API-298."""
    return await catalog.list_service_types(session)


@router.post("/service-types", status_code=status.HTTP_201_CREATED)
async def create_service_type(
    body: catalog.ServiceTypeIn, principal: Catalog, session: DbSession, request: Request
) -> catalog.ServiceTypeAdminOut:
    _check_scope(principal, None)
    return await catalog.create_service_type(session, principal.admin_id, body, client_ip(request))


@router.patch("/service-types/{service_type_id}")
async def update_service_type(
    service_type_id: uuid.UUID,
    body: catalog.ServiceTypePatch,
    principal: Catalog,
    session: DbSession,
    request: Request,
) -> catalog.ServiceTypeAdminOut:
    _check_scope(principal, body)
    return await catalog.update_service_type(
        session, principal.admin_id, service_type_id, body, client_ip(request)
    )


# ---------------------------------------------------------------------- fit matrix
@router.get("/fit-matrix")
async def get_fit_matrix(_: Catalog, session: DbSession) -> FitMatrixOut:
    """API-299."""
    return await admin.fit_matrix(session)


@router.put("/fit-matrix")
async def put_fit_matrix(
    body: FitMatrixIn, principal: Catalog, session: DbSession, request: Request
) -> FitMatrixOut:
    """API-299 (TC-ADM-048): the whole matrix with a reason; audited."""
    _check_scope(principal, None)
    return await admin.put_fit_matrix(session, principal.admin_id, body, client_ip(request))
