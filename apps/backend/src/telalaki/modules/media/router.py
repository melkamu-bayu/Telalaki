"""File endpoints under /v1/files (API-021…023)."""

import uuid

from fastapi import APIRouter, Response, status

from telalaki.core.deps import DbSession
from telalaki.modules.identity.api import PrincipalDep
from telalaki.modules.media.deps import MediaServiceDep
from telalaki.modules.media.schemas import DownloadUrlOut, FileOut, UploadUrlIn, UploadUrlOut

router = APIRouter(prefix="/files", tags=["files"])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.post("/upload-url", status_code=status.HTTP_201_CREATED)
async def upload_url(
    body: UploadUrlIn,
    principal: PrincipalDep,
    session: DbSession,
    service: MediaServiceDep,
    response: Response,
) -> UploadUrlOut:
    """API-021: signed PUT URL for one file (10 min)."""
    _no_store(response)
    return await service.create_upload(session, principal, body)


@router.post("/{file_id}/complete")
async def complete(
    file_id: uuid.UUID,
    principal: PrincipalDep,
    session: DbSession,
    service: MediaServiceDep,
    response: Response,
) -> FileOut:
    """API-022: verify, scan and re-encode; the file is usable once ``scan_status`` is CLEAN."""
    _no_store(response)
    return await service.complete(session, principal, file_id)


@router.get("/{file_id}/download-url")
async def download_url(
    file_id: uuid.UUID,
    principal: PrincipalDep,
    session: DbSession,
    service: MediaServiceDep,
    response: Response,
) -> DownloadUrlOut:
    """API-023: signed GET URL (5 min) for the owner of a clean file."""
    _no_store(response)
    return await service.download_url(session, principal, file_id)
