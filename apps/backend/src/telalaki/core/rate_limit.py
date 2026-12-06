"""Sliding-window rate limiting in Redis (DOC-10 §9, DOC-18 §3).

- A request is checked against several limits at once (e.g. 3 per 15 min AND 10 per 24 h
  per phone). It is counted only if every limit allows it, atomically in one Lua script,
  so a rejected request does not consume quota.
- Identifiers (phone numbers, IPs, device ids) are hashed before they become Redis keys,
  so Redis holds no raw personal data.
- Fail closed: if Redis is unavailable, :class:`RateLimitUnavailableError` is raised and the
  caller must refuse the request (security-sensitive endpoints such as OTP).
"""

import hashlib
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

KEY_PREFIX = "rl:v1"

# KEYS: one per limit. ARGV: now_ms, member, then (window_ms, limit) per key.
# Returns {allowed(0/1), remaining (min over limits), retry_after_ms}.
_SCRIPT = """
local now = tonumber(ARGV[1])
local member = ARGV[2]
local remaining = -1
local retry_after = 0
for i, key in ipairs(KEYS) do
  local window = tonumber(ARGV[1 + i * 2])
  local limit = tonumber(ARGV[2 + i * 2])
  redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
  local count = redis.call('ZCARD', key)
  if count >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local wait = tonumber(oldest[2]) + window - now
    if wait > retry_after then retry_after = wait end
  end
  local left = limit - count - 1
  if remaining < 0 or left < remaining then remaining = left end
end
if retry_after > 0 then return {0, 0, retry_after} end
for i, key in ipairs(KEYS) do
  local window = tonumber(ARGV[1 + i * 2])
  redis.call('ZADD', key, now, member)
  redis.call('PEXPIRE', key, window)
end
return {1, remaining, 0}
"""


@dataclass(frozen=True)
class Limit:
    name: str  # e.g. "otp.request.phone.15m"
    max_requests: int
    window_s: int

    def __post_init__(self) -> None:
        if self.max_requests < 1 or self.window_s < 1:
            raise ValueError("limit and window must be positive")


@dataclass(frozen=True)
class Decision:
    allowed: bool
    remaining: int
    retry_after_s: int


class RateLimitUnavailableError(RuntimeError):
    """Redis could not be reached; the caller must fail closed."""


def limit_key(limit: Limit, identifier: str) -> str:
    """Redis key of ``limit`` for ``identifier`` (also used by tests and support tooling)."""
    digest = hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:32]
    return f"{KEY_PREFIX}:{limit.name}:{digest}"


class RateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._script = redis.register_script(_SCRIPT)

    async def hit(self, checks: Sequence[tuple[Limit, str]], now_ms: int | None = None) -> Decision:
        """Count one request against every (limit, identifier) pair if all allow it."""
        if not checks:
            raise ValueError("at least one limit is required")
        now = int(time.time() * 1000) if now_ms is None else now_ms
        keys = [limit_key(limit, identifier) for limit, identifier in checks]
        args: list[int | str] = [now, f"{now}-{uuid.uuid4().hex}"]
        for limit, _ in checks:
            args += [limit.window_s * 1000, limit.max_requests]
        try:
            allowed, remaining, retry_ms = await self._script(keys=keys, args=args)
        except RedisError as exc:
            raise RateLimitUnavailableError("rate limiter unavailable") from exc
        return Decision(
            allowed=bool(allowed),
            remaining=max(int(remaining), 0),
            retry_after_s=(int(retry_ms) + 999) // 1000,
        )
