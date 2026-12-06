"""The WebSocket connection (DOC-10 §11, FR-SYS-03), served by the realtime process.

Connect to ``/v1/ws?ticket=<one-time ticket>``. Messages are JSON envelopes
``{"type", "id", "ts", "data"}``.

Client to server:
- ``subscribe`` / ``unsubscribe`` ``{"topic": "trip:{id}"}``: the trip's customer or assigned
  driver only; the current status and position are sent at once.
- ``location.update`` (drivers): one point or a list of up to 20.
- ``pong``: answer to the server's ``ping`` (every 25 s, answer within 10 s).

Server to client: ``trip.status``, ``trip.location`` (at most one every 3 s per topic),
``subscribed``, ``ping``, ``error``. Delivery is best-effort; REST is the source of truth.
Admin topics (``ops:city:{id}``) and offers over WebSocket are not implemented yet.
"""

import asyncio
import contextlib
import datetime as dt
import json
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import pubsub
from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError
from telalaki.modules.bookings.api import trip_parties
from telalaki.modules.identity.api import Principal, session_principal
from telalaki.modules.realtime.tickets import redeem
from telalaki.modules.tracking.api import LocationPointIn, current_position, record_locations

log = logging.getLogger("telalaki.realtime")

PING_EVERY_S = 25.0
PONG_WITHIN_S = 10.0
LOCATION_EVERY_S = 3.0
MAX_TOPICS = 5
MAX_POINTS = 20
LOCATIONS_PER_MINUTE = Limit("location.ws.1m", 30, 60)  # [BASELINE] every 2 s at most
POINTS = TypeAdapter(list[LocationPointIn])

# Close codes (4000-4999 are for applications).
UNAUTHORISED, TIMEOUT = 4401, 4408


class Connection:
    def __init__(
        self,
        ws: WebSocket,
        principal: Principal,
        redis: Redis,
        factory: Callable[[], AsyncSession],
    ) -> None:
        self.ws, self.principal, self.redis, self.factory = ws, principal, redis, factory
        self.pubsub = redis.pubsub()
        self.topics: set[str] = set()
        self.subscribed = asyncio.Event()
        self.last_pong = time.monotonic()
        self.last_location: dict[str, float] = {}
        self._send_lock = asyncio.Lock()

    async def send(self, kind: str, data: dict[str, Any]) -> None:
        async with self._send_lock:
            await self.ws.send_text(pubsub.envelope(kind, data))

    async def error(self, code: str, message: str) -> None:
        await self.send("error", {"code": code, "message": message})

    # --- client messages -------------------------------------------------------------

    async def reader(self) -> None:
        while True:
            raw = await self.ws.receive_text()
            try:
                message = json.loads(raw)
                kind = message["type"]
                data = message.get("data") or {}
            except (ValueError, KeyError, TypeError):
                await self.error("BAD_MESSAGE", "Send a JSON envelope with a type.")
                continue
            if kind == "pong":
                self.last_pong = time.monotonic()
            elif kind == "subscribe":
                await self.subscribe(data)
            elif kind == "unsubscribe":
                await self.unsubscribe(data)
            elif kind == "location.update":
                await self.location(data)
            else:
                await self.error("UNKNOWN_TYPE", f"Unknown message type {kind!r}.")

    async def _trip_topic(self, data: Any) -> tuple[str, uuid.UUID] | None:
        topic = data.get("topic") if isinstance(data, dict) else None
        if not isinstance(topic, str) or not topic.startswith("trip:"):
            await self.error("BAD_TOPIC", "Subscribe to trip:{id}.")
            return None
        try:
            return topic, uuid.UUID(topic.removeprefix("trip:"))
        except ValueError:
            await self.error("BAD_TOPIC", "Subscribe to trip:{id}.")
            return None

    async def subscribe(self, data: Any) -> None:
        parsed = await self._trip_topic(data)
        if parsed is None:
            return
        topic, trip_id = parsed
        if topic not in self.topics and len(self.topics) >= MAX_TOPICS:
            await self.error("TOO_MANY_TOPICS", f"At most {MAX_TOPICS} subscriptions.")
            return
        async with self.factory() as session:
            trip = await trip_parties(session, trip_id)
            me = self.principal.user_id
            allowed = trip is not None and (
                (self.principal.app.value == "CUSTOMER" and trip.customer_id == me)
                or (self.principal.app.value == "DRIVER" and trip.driver_id == me)
            )
            if not allowed or trip is None:
                await self.error("FORBIDDEN", "Not your trip.")  # also for unknown trips
                return
            now = dt.datetime.now(dt.UTC)
            position = await current_position(session, trip_id, now)
        await self.pubsub.subscribe(pubsub.channel(topic))
        self.topics.add(topic)
        self.subscribed.set()
        await self.send("subscribed", {"topic": topic})
        await self.send("trip.status", {"trip_id": str(trip_id), "status": trip.status})
        if position is not None:
            self.last_location[topic] = time.monotonic()
            await self.send("trip.location", position.as_event())

    async def unsubscribe(self, data: Any) -> None:
        parsed = await self._trip_topic(data)
        if parsed is None or parsed[0] not in self.topics:
            return
        await self.pubsub.unsubscribe(pubsub.channel(parsed[0]))
        self.topics.discard(parsed[0])

    async def location(self, data: Any) -> None:
        if self.principal.app.value != "DRIVER" or self.principal.user_status != "ACTIVE":
            await self.error("FORBIDDEN", "Only active drivers send locations.")
            return
        items = data if isinstance(data, list) else [data]
        if not 1 <= len(items) <= MAX_POINTS:
            await self.error("BAD_MESSAGE", f"Send 1 to {MAX_POINTS} points.")
            return
        try:
            points = POINTS.validate_python(items)
        except ValidationError:
            await self.error("VALIDATION_ERROR", "Invalid location.")
            return
        try:
            decision = await RateLimiter(self.redis).hit(
                [(LOCATIONS_PER_MINUTE, str(self.principal.user_id))]
            )
        except RateLimitUnavailableError:
            await self.error("SERVICE_UNAVAILABLE", "Try again shortly.")
            return
        if not decision.allowed:
            await self.error("RATE_LIMITED", "Too many location updates.")
            return
        async with self.factory() as session:
            await record_locations(
                session, self.redis, self.principal.user_id, points, dt.datetime.now(dt.UTC)
            )

    # --- server side -----------------------------------------------------------------

    async def forwarder(self) -> None:
        await self.subscribed.wait()
        while True:
            message = await self.pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message is None:
                continue
            topic = str(message["channel"]).removeprefix(pubsub.PREFIX)
            if topic not in self.topics:
                continue
            text = str(message["data"])
            try:
                kind = json.loads(text).get("type")
            except ValueError:
                continue
            if kind == "trip.location":
                now = time.monotonic()
                if now - self.last_location.get(topic, 0.0) < LOCATION_EVERY_S:
                    continue  # throttled; the next update carries the newer position
                self.last_location[topic] = now
            async with self._send_lock:
                await self.ws.send_text(text)

    async def heartbeat(self) -> None:
        while True:
            await asyncio.sleep(PING_EVERY_S)
            await self.send("ping", {})
            await asyncio.sleep(PONG_WITHIN_S)
            if time.monotonic() - self.last_pong > PING_EVERY_S + PONG_WITHIN_S:
                await self.ws.close(code=TIMEOUT)
                return

    async def run(self) -> None:
        tasks = [
            asyncio.create_task(self.reader()),
            asyncio.create_task(self.forwarder()),
            asyncio.create_task(self.heartbeat()),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                exc = task.exception()
                if exc is not None and not isinstance(exc, WebSocketDisconnect):
                    log.warning("websocket closed on error", exc_info=exc)
        finally:
            for task in tasks:
                task.cancel()
            with contextlib.suppress(RedisError, OSError):
                await self.pubsub.aclose()


async def websocket_endpoint(ws: WebSocket) -> None:
    redis: Redis = ws.app.state.redis
    factory: Callable[[], AsyncSession] = ws.app.state.session_factory
    ticket = ws.query_params.get("ticket", "")
    claims = await redeem(redis, ticket) if ticket else None
    principal = None
    if claims is not None:
        async with factory() as session:
            principal = await session_principal(session, claims.user_id, claims.session_id)
    if principal is None or principal.app.value != claims.app:  # type: ignore[union-attr]
        await ws.close(code=UNAUTHORISED)
        return
    await ws.accept()
    await Connection(ws, principal, redis, factory).run()
