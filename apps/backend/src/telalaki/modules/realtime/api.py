"""Public interface of the realtime module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.realtime.router import router
from telalaki.modules.realtime.socket import websocket_endpoint

__all__ = ["router", "websocket_endpoint"]
