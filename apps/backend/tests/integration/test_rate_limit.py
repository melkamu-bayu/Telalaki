"""Sliding-window limiter against real Redis (REDIS_URL)."""

import os
import uuid
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError

pytestmark = pytest.mark.integration


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(os.environ["REDIS_URL"])
    try:
        yield client
    finally:
        await client.aclose()


def _limit(n: int, window_s: int) -> Limit:
    return Limit(f"test.{uuid.uuid4().hex}", n, window_s)


async def test_allows_up_to_limit_then_blocks(redis: Redis) -> None:
    limiter, limit = RateLimiter(redis), _limit(3, 900)
    results = [
        await limiter.hit([(limit, "+251911000001")], now_ms=1_000_000 + i) for i in range(4)
    ]
    assert [r.allowed for r in results] == [True, True, True, False]
    assert [r.remaining for r in results[:3]] == [2, 1, 0]
    assert 899 <= results[3].retry_after_s <= 900


async def test_window_slides(redis: Redis) -> None:
    limiter, limit = RateLimiter(redis), _limit(1, 60)
    assert (await limiter.hit([(limit, "x")], now_ms=0)).allowed
    assert not (await limiter.hit([(limit, "x")], now_ms=59_000)).allowed
    assert (await limiter.hit([(limit, "x")], now_ms=60_001)).allowed


async def test_identifiers_are_independent(redis: Redis) -> None:
    limiter, limit = RateLimiter(redis), _limit(1, 60)
    assert (await limiter.hit([(limit, "+251911000001")], now_ms=0)).allowed
    assert (await limiter.hit([(limit, "+251911000002")], now_ms=0)).allowed


async def test_rejected_request_consumes_no_quota_in_other_limits(redis: Redis) -> None:
    limiter = RateLimiter(redis)
    short, long = _limit(1, 60), _limit(5, 86_400)
    assert (await limiter.hit([(short, "p"), (long, "p")], now_ms=0)).allowed
    for t in (1, 2, 3):  # blocked by the short window
        assert not (await limiter.hit([(short, "p"), (long, "p")], now_ms=t)).allowed
    decision = await limiter.hit([(short, "p"), (long, "p")], now_ms=61_000)
    assert decision.allowed
    assert decision.remaining == 0  # short: 0 left; long: 3 left -> min
    assert await redis.zcard(next(iter(await redis.keys(f"rl:v1:{long.name}:*")))) == 2


async def test_no_raw_identifier_in_redis_keys(redis: Redis) -> None:
    limiter, limit = RateLimiter(redis), _limit(5, 60)
    await limiter.hit([(limit, "+251911234567")], now_ms=0)
    keys = [k.decode() for k in await redis.keys(f"rl:v1:{limit.name}:*")]
    assert len(keys) == 1
    assert "251911234567" not in keys[0]


async def test_fails_closed_when_redis_unreachable() -> None:
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    try:
        with pytest.raises(RateLimitUnavailableError):
            await RateLimiter(dead).hit([(_limit(1, 60), "x")])
    finally:
        await dead.aclose()
