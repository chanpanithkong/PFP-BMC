import redis.asyncio as aioredis
from fastapi import HTTPException, Request

from app.core.config import get_settings

rds: aioredis.Redis = aioredis.from_url(get_settings().REDIS_URL, decode_responses=True)


async def hit(name: str, key: str, limit: int, seconds: int) -> None:
    """Fixed-window counter shared by every API process. Raises 429 above the limit."""
    bucket = f"rate:{name}:{key}"
    async with rds.pipeline(transaction=True) as pipe:
        pipe.incr(bucket)
        pipe.expire(bucket, seconds, nx=True)
        count, _ = await pipe.execute()
    if count > limit * get_settings().RATE_LIMIT_FACTOR:
        raise HTTPException(429, "Too many requests. Try again later.")


def client_ip(request: Request) -> str:
    # Only the proxy can reach the API port, and it overwrites X-Real-IP.
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")


def limit_ip(name: str, limit: int, seconds: int):
    async def check(request: Request) -> None:
        await hit(name, client_ip(request), limit, seconds)

    return check
