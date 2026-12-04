"""Small Redis-backed fixed-window limiter for authentication endpoints."""
import hashlib

from fastapi import HTTPException
from redis import Redis

from app.core.config import settings

_redis = Redis.from_url(settings.redis_url, decode_responses=True)
_INCREMENT = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return current
"""


def consume_rate_limit(scope: str, identity: str, limit: int, window_seconds: int) -> None:
    digest = hashlib.sha256(identity.casefold().encode("utf-8")).hexdigest()
    try:
        count = int(_redis.eval(_INCREMENT, 1, f"salesqa:ratelimit:{scope}:{digest}", window_seconds))
    except Exception as exc:
        raise HTTPException(503, "Authentication is temporarily unavailable; retry shortly.") from exc
    if count > limit:
        raise HTTPException(429, "Too many attempts. Wait before trying again.", headers={"Retry-After": str(window_seconds)})
