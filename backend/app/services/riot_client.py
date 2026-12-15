"""Async Riot Games API client with platform/regional routing, rate-limiting, and caching."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
import logging
import time
from typing import Any
from urllib.parse import quote

import httpx
from redis.exceptions import RedisError

from app.config import Settings, get_settings
from app.services.cache import CacheService

logger = logging.getLogger(__name__)

# Platform routing -> Regional routing (Account-V1 & Match-V5)
PLATFORM_TO_REGIONAL: dict[str, str] = {
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    "euw1": "europe",
    "eun1": "europe",
    "tr1": "europe",
    "ru": "europe",
    "me1": "europe",
    "kr": "asia",
    "jp1": "asia",
    "oc1": "sea",
    "ph2": "sea",
    "sg2": "sea",
    "th2": "sea",
    "tw2": "sea",
    "vn2": "sea",
}

VALID_REGIONAL_ROUTES = {"americas", "europe", "asia", "sea"}

# Cache TTLs (seconds)
TTL_ACCOUNT_SECONDS = 86400  # 24h
TTL_MATCH_DETAIL_SECONDS = 86400  # 24h
TTL_ACTIVE_GAME_SECONDS = 60  # 60s
TTL_CHALLENGER_SECONDS = 1800  # 30m

_PLACEHOLDER_KEYS = {"", "rgapi-your-api-key-here", "your-api-key-here", "changeme"}


class RiotAPIError(Exception):
    """Base exception for Riot API client errors."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class RiotAPIKeyMissingError(RiotAPIError):
    """Raised when RIOT_API_KEY is missing, placeholder, expired (401), or forbidden (403)."""

    def __init__(self, message: str = "RIOT_API_KEY no está configurada o ha expirado.", status_code: int = 503) -> None:
        super().__init__(message, status_code=status_code)


class RiotNotFoundError(RiotAPIError):
    """Raised when Riot API returns HTTP 404 (player or active game not found)."""

    def __init__(self, message: str = "Recurso no encontrado en Riot API.") -> None:
        super().__init__(message, status_code=404)


class RiotRateLimitError(RiotAPIError):
    """Raised when Riot API rate limit retries are exhausted."""

    def __init__(self, message: str = "Límite de peticiones de Riot API excedido (429).") -> None:
        super().__init__(message, status_code=429)


def normalize_platform(platform: str) -> str:
    """Normalize and validate a Riot platform ID (e.g. 'LA2' -> 'la2')."""
    normalized = platform.strip().lower()
    if normalized not in PLATFORM_TO_REGIONAL:
        supported = ", ".join(sorted(PLATFORM_TO_REGIONAL.keys()))
        raise ValueError(f"Plataforma no soportada: '{platform}'. Soportadas: {supported}")
    return normalized


def platform_to_regional(region_or_platform: str) -> str:
    """Translate a platform routing value (la2, kr, euw1...) to a regional route (americas, asia, europe)."""
    normalized = region_or_platform.strip().lower()
    if normalized in VALID_REGIONAL_ROUTES:
        return normalized
    if normalized in PLATFORM_TO_REGIONAL:
        return PLATFORM_TO_REGIONAL[normalized]
    raise ValueError(f"Región o plataforma no soportada: '{region_or_platform}'")


class SlidingWindowRateLimiter:
    """Dual sliding-window rate limiter (Redis-backed with asyncio in-memory fallback).

    Default Riot personal/dev limits:
      - 20 requests per 1 second
      - 100 requests per 120 seconds (2 minutes)
    """

    def __init__(
        self,
        cache: CacheService | None = None,
        *,
        limits: tuple[tuple[int, float], ...] = ((20, 1.0), (100, 120.0)),
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
        key_prefix: str = "riot:ratelimit",
    ) -> None:
        self._cache = cache
        self._limits = limits
        self._sleep = sleep_fn
        self._key_prefix = key_prefix
        self._lock = asyncio.Lock()
        self._windows: dict[float, deque[float]] = {window: deque() for _, window in limits}

    async def acquire(self) -> None:
        """Wait until a request slot is available across all configured rate-limit windows."""
        while True:
            wait_seconds = await self._try_acquire_redis()
            if wait_seconds is None:
                wait_seconds = await self._try_acquire_memory()
            if wait_seconds <= 0.0:
                return
            await self._sleep(wait_seconds)

    async def _try_acquire_redis(self) -> float | None:
        """Attempt sliding-window acquisition via Redis ZSET. Returns None if Redis unavailable."""
        if self._cache is None:
            return None
        client = self._cache._get_redis()
        if client is None:
            return None

        now = time.time()
        try:
            max_wait = 0.0
            for max_requests, window_secs in self._limits:
                key = f"{self._key_prefix}:{int(window_secs)}s"
                cutoff = now - window_secs
                await client.zremrangebyscore(key, "-inf", cutoff)
                count = await client.zcard(key)
                if count >= max_requests:
                    oldest = await client.zrange(key, 0, 0, withscores=True)
                    if oldest:
                        oldest_ts = float(oldest[0][1])
                        wait = (oldest_ts + window_secs) - now + 0.02
                        max_wait = max(max_wait, wait)
                    else:
                        max_wait = max(max_wait, 0.1)

            if max_wait > 0.0:
                return max_wait

            member = f"{now:.6f}-{time.monotonic_ns()}"
            pipe = client.pipeline()
            for _, window_secs in self._limits:
                key = f"{self._key_prefix}:{int(window_secs)}s"
                pipe.zadd(key, {member: now})
                pipe.expire(key, int(window_secs) + 5)
            await pipe.execute()
            return 0.0
        except (RedisError, OSError) as exc:
            self._cache._mark_redis_down(exc)
            return None

    async def _try_acquire_memory(self) -> float:
        """In-memory asyncio sliding-window limiter."""
        async with self._lock:
            now = time.monotonic()
            max_wait = 0.0
            for max_requests, window_secs in self._limits:
                dq = self._windows[window_secs]
                cutoff = now - window_secs
                while dq and dq[0] <= cutoff:
                    dq.popleft()
                if len(dq) >= max_requests:
                    wait = (dq[0] + window_secs) - now + 0.01
                    max_wait = max(max_wait, wait)

            if max_wait > 0.0:
                return max_wait

            for _, window_secs in self._limits:
                self._windows[window_secs].append(now)
            return 0.0


class RiotAPIClient:
    """Async Riot Games API client with automatic regional routing, caching, and 429 retry."""

    def __init__(
        self,
        api_key: str | None = None,
        cache: CacheService | None = None,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_retries: int = 3,
    ) -> None:
        self.settings = settings or get_settings()
        self.api_key = (api_key if api_key is not None else self.settings.riot_api_key).strip()
        self.cache = cache or CacheService(self.settings.redis_url)
        self._external_client = http_client
        self._sleep = sleep_fn
        self._max_retries = max_retries
        self.rate_limiter = rate_limiter or SlidingWindowRateLimiter(
            cache=self.cache,
            sleep_fn=sleep_fn,
        )

    def has_valid_api_key(self) -> bool:
        """Return True if a non-placeholder RIOT_API_KEY is configured."""
        return self.api_key.lower() not in _PLACEHOLDER_KEYS

    def _ensure_api_key(self) -> None:
        if not self.has_valid_api_key():
            raise RiotAPIKeyMissingError(
                "RIOT_API_KEY no está configurada. Agrega una clave válida en .env o usa ?demo=true."
            )

    async def _request_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        """Execute an authenticated GET request with rate-limiting and 429 Retry-After handling."""
        self._ensure_api_key()
        headers = {"X-Riot-Token": self.api_key}

        for attempt in range(self._max_retries + 1):
            await self.rate_limiter.acquire()

            if self._external_client is not None:
                response = await self._external_client.get(url, headers=headers, params=params)
            else:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    response = await client.get(url, headers=headers, params=params)

            if response.status_code == 200:
                return response.json()

            if response.status_code == 429:
                retry_after_raw = response.headers.get("Retry-After", "1")
                try:
                    retry_after = max(0.05, float(retry_after_raw))
                except ValueError:
                    retry_after = 1.0

                if attempt < self._max_retries:
                    logger.warning(
                        "Riot API 429 Too Many Requests (%s). Retrying in %.2fs (attempt %d/%d).",
                        url,
                        retry_after,
                        attempt + 1,
                        self._max_retries,
                    )
                    await self._sleep(retry_after)
                    continue
                raise RiotRateLimitError(
                    f"Riot API devolvió 429 después de {self._max_retries} reintentos."
                )

            if response.status_code in (401, 403):
                raise RiotAPIKeyMissingError(
                    "La RIOT_API_KEY es inválida o expiró (HTTP "
                    f"{response.status_code}). Renuévala en developer.riotgames.com o usa ?demo=true."
                )

            if response.status_code == 404:
                raise RiotNotFoundError(f"Recurso no encontrado en Riot API (404): {url}")

            if response.status_code >= 500 and attempt < self._max_retries:
                await self._sleep(0.5 * (attempt + 1))
                continue

            raise RiotAPIError(
                f"Error inesperado de Riot API (HTTP {response.status_code}): {response.text[:200]}",
                status_code=response.status_code,
            )

        raise RiotRateLimitError()

    async def get_account_by_riot_id(
        self,
        game_name: str,
        tag_line: str,
        region: str,
    ) -> dict[str, Any]:
        """Fetch account info (including `puuid`) via Account-V1 (cached 24h)."""
        regional = platform_to_regional(region)
        cache_key = f"riot:account:{regional}:{game_name.strip().lower()}:{tag_line.strip().lower()}"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, dict) and cached.get("puuid"):
            return cached

        encoded_name = quote(game_name.strip(), safe="")
        encoded_tag = quote(tag_line.strip(), safe="")
        url = (
            f"https://{regional}.api.riotgames.com/riot/account/v1/accounts/"
            f"by-riot-id/{encoded_name}/{encoded_tag}"
        )
        data = await self._request_json(url)
        await self.cache.set_json(cache_key, data, ttl_seconds=TTL_ACCOUNT_SECONDS)
        return data

    async def get_challenger_entries(
        self,
        platform: str,
        queue: str = "RANKED_SOLO_5x5",
    ) -> list[dict[str, Any]]:
        """Fetch Challenger ladder entries via League-V4 sorted by LP descending."""
        plat = normalize_platform(platform)
        cache_key = f"riot:challenger:{plat}:{queue}"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, list) and cached:
            return cached

        url = f"https://{plat}.api.riotgames.com/lol/league/v4/challengerleagues/by-queue/{queue}"
        payload = await self._request_json(url)
        entries = list(payload.get("entries") or [])
        entries.sort(key=lambda e: int(e.get("leaguePoints", 0) or 0), reverse=True)
        await self.cache.set_json(cache_key, entries, ttl_seconds=TTL_CHALLENGER_SECONDS)
        return entries

    async def get_summoner_by_id(self, summoner_id: str, platform: str) -> dict[str, Any]:
        """Resolve a legacy encrypted summonerId to summoner info (including `puuid`)."""
        plat = normalize_platform(platform)
        cache_key = f"riot:summoner:{plat}:{summoner_id}"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, dict) and cached.get("puuid"):
            return cached

        url = f"https://{plat}.api.riotgames.com/lol/summoner/v4/summoners/{quote(summoner_id, safe='')}"
        data = await self._request_json(url)
        await self.cache.set_json(cache_key, data, ttl_seconds=TTL_ACCOUNT_SECONDS)
        return data

    async def get_match_ids(
        self,
        puuid: str,
        region: str,
        count: int = 10,
        queue: int = 420,
    ) -> list[str]:
        """Fetch recent match IDs for a player via Match-V5."""
        regional = platform_to_regional(region)
        url = f"https://{regional}.api.riotgames.com/lol/match/v5/matches/by-puuid/{quote(puuid, safe='')}/ids"
        params = {"queue": queue, "count": count}
        data = await self._request_json(url, params=params)
        return [str(match_id) for match_id in (data or [])]

    async def get_match_detail(self, match_id: str, region: str) -> dict[str, Any]:
        """Fetch full match timeline/summary via Match-V5 (cached 24h)."""
        regional = platform_to_regional(region)
        cache_key = f"riot:match:{regional}:{match_id}"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, dict) and cached.get("info"):
            return cached

        url = f"https://{regional}.api.riotgames.com/lol/match/v5/matches/{quote(match_id, safe='')}"
        data = await self._request_json(url)
        await self.cache.set_json(cache_key, data, ttl_seconds=TTL_MATCH_DETAIL_SECONDS)
        return data

    async def get_active_game(self, puuid: str, platform: str) -> dict[str, Any]:
        """Fetch active game info via Spectator-V5 (cached 60s). Raises RiotNotFoundError if not in game."""
        plat = normalize_platform(platform)
        cache_key = f"riot:active_game:{plat}:{puuid}"
        cached = await self.cache.get_json(cache_key)
        if isinstance(cached, dict) and cached.get("participants"):
            return cached

        url = (
            f"https://{plat}.api.riotgames.com/lol/spectator/v5/active-games/"
            f"by-summoner/{quote(puuid, safe='')}"
        )
        data = await self._request_json(url)
        await self.cache.set_json(cache_key, data, ttl_seconds=TTL_ACTIVE_GAME_SECONDS)
        return data
