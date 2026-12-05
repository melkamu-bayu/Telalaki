"""Public interface of the media module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.media.deps import MediaStaticDep, build_media_static
from telalaki.modules.media.router import router
from telalaki.modules.media.schemas import DownloadUrlOut
from telalaki.modules.media.service import (
    MediaStatic,
    attach_file,
    purge_stale_uploads,
    release_file,
    review_urls,
)

__all__ = [
    "DownloadUrlOut",
    "MediaStatic",
    "MediaStaticDep",
    "attach_file",
    "build_media_static",
    "purge_stale_uploads",
    "release_file",
    "review_urls",
    "router",
]
