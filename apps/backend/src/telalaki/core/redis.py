"""Redis client factory (DOC-07 §8)."""

from redis.asyncio import Redis


def create_redis(url: str) -> Redis:
    return Redis.from_url(url, decode_responses=True, socket_timeout=2.0)


async def ping(client: Redis) -> None:
    await client.ping()
