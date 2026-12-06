"""Realtime fan-out over Redis pub/sub (DOC-07 §8, DOC-10 §11).

Any process publishes an envelope to a topic (``trip:{id}``); the realtime process forwards
it to the WebSocket clients subscribed to that topic. Delivery is best-effort: clients
recover state through REST.
"""

import datetime as dt
import json
import logging
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from telalaki.core.ids import uuid7

log = logging.getLogger("telalaki.pubsub")
PREFIX = "rt:"


def channel(topic: str) -> str:
    return PREFIX + topic


def envelope(kind: str, data: dict[str, Any]) -> str:
    return json.dumps(
        {"type": kind, "id": str(uuid7()), "ts": dt.datetime.now(dt.UTC).isoformat(), "data": data},
        default=str,
    )


async def publish(redis: Redis | None, topic: str, kind: str, data: dict[str, Any]) -> None:
    """Never fails the caller: a lost message only delays the client until it refreshes."""
    if redis is None:
        return
    try:
        await redis.publish(channel(topic), envelope(kind, data))
    except (RedisError, OSError):
        log.warning("realtime publish failed", extra={"topic": topic, "type": kind})
