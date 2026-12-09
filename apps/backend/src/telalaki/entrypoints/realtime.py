"""WebSocket process (DOC-07 §8, DOC-10 §11):
`uvicorn telalaki.entrypoints.realtime:create_app --factory`.

Trip status and driver positions reach subscribers through Redis pub/sub, so any number of
realtime processes can run without sticky sessions.
"""

from fastapi import FastAPI

from telalaki.core.app_factory import build_app
from telalaki.core.config import Settings, get_settings
from telalaki.entrypoints import schema
from telalaki.modules.realtime.api import websocket_endpoint


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.redis_url is None:
        raise RuntimeError("REDIS_URL is required for the realtime process")
    app = build_app("Telalaki Realtime", settings=settings)
    app.add_api_websocket_route("/v1/ws", websocket_endpoint)
    assert schema.MODEL_MODULES  # every model registered for cross-module foreign keys
    return app
