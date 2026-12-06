"""Media dependencies. ``MediaStatic`` (storage and scanner clients) is built once at start."""

from typing import Annotated

from fastapi import Depends, Request

from telalaki.core.config import Settings
from telalaki.core.deps import RedisDep
from telalaki.core.rate_limit import RateLimiter
from telalaki.integrations.malware import scanner_from_settings
from telalaki.integrations.storage import storage_from_settings
from telalaki.modules.media.service import MediaService, MediaStatic


def build_media_static(settings: Settings) -> MediaStatic:
    """Fails at start-up when staging/production lack storage or the scanner."""
    return MediaStatic(
        storage=storage_from_settings(settings), scanner=scanner_from_settings(settings)
    )


def media_service(request: Request, redis: RedisDep) -> MediaService:
    static: MediaStatic = request.app.state.media_static
    return MediaService(static, RateLimiter(redis))


MediaServiceDep = Annotated[MediaService, Depends(media_service)]


def media_static(request: Request) -> MediaStatic:
    static: MediaStatic = request.app.state.media_static
    return static


MediaStaticDep = Annotated[MediaStatic, Depends(media_static)]
