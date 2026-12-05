"""Public interface of the media module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.media.deps import build_media_static
from telalaki.modules.media.router import router
from telalaki.modules.media.service import MediaStatic, purge_stale_uploads

__all__ = ["MediaStatic", "build_media_static", "purge_stale_uploads", "router"]
