"""Public catalog endpoints under /v1/catalog."""

from fastapi import APIRouter, Response

from telalaki.core.deps import DbSession, SettingsDep
from telalaki.modules.catalog import service
from telalaki.modules.catalog.schemas import AppConfigOut

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/app-config")
async def app_config(session: DbSession, settings: SettingsDep, response: Response) -> AppConfigOut:
    """API-014: read by the apps at start (CS-01, DS-01). Public, no personal data."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await service.app_config(session, production=settings.is_production)
