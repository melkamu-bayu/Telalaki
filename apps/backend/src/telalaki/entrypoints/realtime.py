"""WebSocket process (DOC-07 §8). Location ingest and offer streams arrive in Milestone 2."""

from fastapi import FastAPI

from telalaki.core.app_factory import build_app


def create_app() -> FastAPI:
    return build_app("Telalaki Realtime")
