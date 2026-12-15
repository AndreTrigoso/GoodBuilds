"""Redis cache wrapper with transparent in-memory TTL fallback."""

import json
import logging
import time
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class CacheService:
    """Async JSON cache backed by Redis with automatic in-memory fallback."""

    def __init__(self, redis_url: str | None = None) -> None:
        self._redis_url = redis_url
        self._redis: Redis | None = None
        self._redis_unavailable_until: float = 0.0
        self._memory: dict[str, tuple[float, str]] = {}

    def _get_redis(self) -> Redis | None:
        if not self._redis_url:
            return None
        if time.monotonic() < self._redis_unavailable_until:
            return None
        if self._redis is None:
            self._redis = Redis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_connect_timeout=1.0,
                socket_timeout=1.5,
            )
        return self._redis

    def _mark_redis_down(self, exc: Exception) -> None:
        logger.debug("Redis unavailable (%s); falling back to in-memory cache.", exc)
        # Avoid blocking every request for 30s if local Redis is not running
        self._redis_unavailable_until = time.monotonic() + 30.0

    async def get_json(self, key: str) -> Any | None:
        client = self._get_redis()
        if client is not None:
            try:
                raw = await client.get(key)
                if raw is not None:
                    return json.loads(raw)
            except (RedisError, OSError) as exc:
                self._mark_redis_down(exc)

        entry = self._memory.get(key)
        if entry is None:
            return None
        expires_at, raw = entry
        if time.monotonic() > expires_at:
            self._memory.pop(key, None)
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_seconds: int = 43200) -> None:
        serialized = json.dumps(value, ensure_ascii=False)
        self._memory[key] = (time.monotonic() + ttl_seconds, serialized)

        client = self._get_redis()
        if client is not None:
            try:
                await client.set(key, serialized, ex=ttl_seconds)
            except (RedisError, OSError) as exc:
                self._mark_redis_down(exc)

    async def ping(self) -> tuple[bool, str]:
        """Return (is_redis_connected, status_description)."""
        if not self._redis_url:
            return False, "memory_fallback (no REDIS_URL)"
        try:
            client = self._redis or Redis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
            )
            self._redis = client
            if await client.ping():
                self._redis_unavailable_until = 0.0
                return True, "connected (redis)"
        except (RedisError, OSError):
            pass
        return False, "memory_fallback (redis unreachable)"

    def clear_memory(self) -> None:
        self._memory.clear()

    async def close(self) -> None:
        if self._redis is not None:
            try:
                await self._redis.aclose()
            except Exception:
                pass
            self._redis = None
