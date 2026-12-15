"""Unit tests for RiotAPIClient: regional routing, rate-limiting, 429 Retry-After, and caching."""

from __future__ import annotations

import httpx
import pytest

from app.services.cache import CacheService
from app.services.riot_client import (
    RiotAPIClient,
    RiotAPIKeyMissingError,
    RiotNotFoundError,
    RiotRateLimitError,
    SlidingWindowRateLimiter,
    platform_to_regional,
)


def test_platform_to_regional_translation():
    assert platform_to_regional("la2") == "americas"
    assert platform_to_regional("LA1") == "americas"
    assert platform_to_regional("na1") == "americas"
    assert platform_to_regional("br1") == "americas"
    assert platform_to_regional("euw1") == "europe"
    assert platform_to_regional("kr") == "asia"
    assert platform_to_regional("americas") == "americas"

    with pytest.raises(ValueError):
        platform_to_regional("unknown_region")


@pytest.mark.asyncio
async def test_retry_after_on_429_succeeds_automatically():
    attempts = 0
    sleep_delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleep_delays.append(seconds)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        assert request.headers.get("X-Riot-Token") == "RGAPI-test-key"
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={"status": {"status_code": 429}})
        return httpx.Response(
            200,
            json={"puuid": "puuid-123", "gameName": "Faker", "tagLine": "KR1"},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    riot = RiotAPIClient(
        api_key="RGAPI-test-key",
        cache=CacheService(redis_url=None),
        http_client=client,
        sleep_fn=fake_sleep,
        max_retries=2,
    )

    account = await riot.get_account_by_riot_id("Faker", "KR1", "kr")
    assert account["puuid"] == "puuid-123"
    assert attempts == 2
    assert sleep_delays == [2.0]

    # Second call must come from cache without hitting HTTP transport again
    account_cached = await riot.get_account_by_riot_id("Faker", "KR1", "kr")
    assert account_cached["puuid"] == "puuid-123"
    assert attempts == 2


@pytest.mark.asyncio
async def test_429_exhausted_raises_rate_limit_error():
    sleep_delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleep_delays.append(seconds)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "1"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    riot = RiotAPIClient(
        api_key="RGAPI-test-key",
        cache=CacheService(redis_url=None),
        http_client=client,
        sleep_fn=fake_sleep,
        max_retries=2,
    )

    with pytest.raises(RiotRateLimitError):
        await riot.get_match_ids("puuid-123", "la2", count=5)

    assert len(sleep_delays) == 2


@pytest.mark.asyncio
async def test_missing_or_expired_api_key_and_404_errors():
    # Missing/placeholder key fails fast without HTTP request
    riot_missing = RiotAPIClient(
        api_key="RGAPI-your-api-key-here",
        cache=CacheService(redis_url=None),
    )
    with pytest.raises(RiotAPIKeyMissingError):
        await riot_missing.get_active_game("puuid-123", "la2")

    # 403 Forbidden from Riot -> RiotAPIKeyMissingError
    def forbidden_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"status": {"message": "Forbidden"}})

    riot_expired = RiotAPIClient(
        api_key="RGAPI-expired-key",
        cache=CacheService(redis_url=None),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(forbidden_handler)),
    )
    with pytest.raises(RiotAPIKeyMissingError):
        await riot_expired.get_challenger_entries("kr")

    # 404 Not Found -> RiotNotFoundError
    def not_found_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"status": {"message": "Data not found"}})

    riot_404 = RiotAPIClient(
        api_key="RGAPI-valid-key",
        cache=CacheService(redis_url=None),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(not_found_handler)),
    )
    with pytest.raises(RiotNotFoundError):
        await riot_404.get_active_game("puuid-offline", "la2")


@pytest.mark.asyncio
async def test_endpoints_use_correct_regional_and_platform_urls():
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requested_urls.append(url)
        if "/riot/account/v1/" in url:
            return httpx.Response(200, json={"puuid": "p-1", "gameName": "Hide", "tagLine": "LAS"})
        if "/lol/league/v4/challengerleagues/" in url:
            return httpx.Response(200, json={"entries": [{"puuid": "p-1", "leaguePoints": 1200}]})
        if "/lol/match/v5/matches/by-puuid/" in url:
            return httpx.Response(200, json=["LA2_1001"])
        if "/lol/match/v5/matches/LA2_1001" in url:
            return httpx.Response(200, json={"metadata": {"matchId": "LA2_1001"}, "info": {"gameDuration": 1800}})
        if "/lol/spectator/v5/active-games/" in url:
            return httpx.Response(200, json={"gameId": 777, "participants": [{"puuid": "p-1"}]})
        return httpx.Response(404)

    riot = RiotAPIClient(
        api_key="RGAPI-valid-key",
        cache=CacheService(redis_url=None),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )

    await riot.get_account_by_riot_id("Hide", "LAS", "la2")
    entries = await riot.get_challenger_entries("la2")
    mids = await riot.get_match_ids("p-1", "la2", count=5, queue=420)
    detail = await riot.get_match_detail("LA2_1001", "la2")
    active = await riot.get_active_game("p-1", "la2")

    assert entries[0]["puuid"] == "p-1"
    assert mids == ["LA2_1001"]
    assert detail["info"]["gameDuration"] == 1800
    assert active["gameId"] == 777

    assert requested_urls[0].startswith("https://americas.api.riotgames.com/riot/account/v1/")
    assert requested_urls[1].startswith("https://la2.api.riotgames.com/lol/league/v4/")
    assert requested_urls[2].startswith("https://americas.api.riotgames.com/lol/match/v5/")
    assert requested_urls[3].startswith("https://americas.api.riotgames.com/lol/match/v5/matches/LA2_1001")
    assert requested_urls[4].startswith("https://la2.api.riotgames.com/lol/spectator/v5/")


@pytest.mark.asyncio
async def test_sliding_window_rate_limiter_enforces_limit_in_memory():
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)
        # Clear window so loop exits on test check
        limiter._windows[1.0].clear()

    limiter = SlidingWindowRateLimiter(
        cache=None,
        limits=((2, 1.0),),
        sleep_fn=fake_sleep,
    )
    await limiter.acquire()
    await limiter.acquire()
    assert waits == []
    await limiter.acquire()
    assert len(waits) == 1
    assert waits[0] > 0
