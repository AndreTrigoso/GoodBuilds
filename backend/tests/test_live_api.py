"""Integration tests for GET /api/live/{platform}/{game_name}/{tag_line}."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_cache_service, get_ddragon_service, get_riot_client
from app.main import create_app
from app.schemas.models import LiveGameResponse
from app.services.cache import CacheService
from app.services.ddragon import DataDragonService
from app.services.riot_client import RiotAPIClient


def _make_live_test_client(
    ddragon_service: DataDragonService,
    async_session_factory,
    riot_client: RiotAPIClient,
) -> TestClient:
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with async_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ddragon_service] = lambda: ddragon_service
    app.dependency_overrides[get_cache_service] = lambda: ddragon_service.cache
    app.dependency_overrides[get_riot_client] = lambda: riot_client
    return TestClient(app)


def test_live_endpoint_normal_mocked_game(ddragon_service: DataDragonService, async_session_factory):
    def riot_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/riot/account/v1/" in url:
            return httpx.Response(
                200,
                json={"puuid": "puuid-target", "gameName": "ProADC", "tagLine": "LAS"},
            )
        if "/lol/spectator/v5/active-games/" in url:
            return httpx.Response(
                200,
                json={
                    "gameId": 55512345,
                    "gameMode": "CLASSIC",
                    "gameLength": 360,
                    "participants": [
                        # Ally team (100)
                        {"puuid": "p-top", "riotId": "Top#LAS", "teamId": 100, "championId": 122, "spell1Id": 4, "spell2Id": 12},
                        {"puuid": "p-jg", "riotId": "Jg#LAS", "teamId": 100, "championId": 59, "spell1Id": 4, "spell2Id": 11},
                        {"puuid": "p-mid", "riotId": "Mid#LAS", "teamId": 100, "championId": 103, "spell1Id": 4, "spell2Id": 14},
                        {"puuid": "puuid-target", "riotId": "ProADC#LAS", "teamId": 100, "championId": 222, "spell1Id": 4, "spell2Id": 7},
                        {"puuid": "p-sup", "riotId": "Sup#LAS", "teamId": 100, "championId": 117, "spell1Id": 4, "spell2Id": 3},
                        # Enemy team (200): 4 AP + heavy CC
                        {"puuid": "e-1", "riotId": "E1#LAS", "teamId": 200, "championId": 54, "spell1Id": 4, "spell2Id": 12},
                        {"puuid": "e-2", "riotId": "E2#LAS", "teamId": 200, "championId": 32, "spell1Id": 4, "spell2Id": 11},
                        {"puuid": "e-3", "riotId": "E3#LAS", "teamId": 200, "championId": 127, "spell1Id": 4, "spell2Id": 12},
                        {"puuid": "e-4", "riotId": "E4#LAS", "teamId": 200, "championId": 202, "spell1Id": 4, "spell2Id": 7},
                        {"puuid": "e-5", "riotId": "E5#LAS", "teamId": 200, "championId": 25, "spell1Id": 4, "spell2Id": 14},
                    ],
                },
            )
        return httpx.Response(404)

    riot = RiotAPIClient(
        api_key="RGAPI-valid-test-key",
        cache=CacheService(redis_url=None),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(riot_handler)),
    )

    with _make_live_test_client(ddragon_service, async_session_factory, riot) as client:
        response = client.get("/api/live/la2/ProADC/LAS")
        assert response.status_code == 200
        parsed = LiveGameResponse.model_validate(response.json())

        assert parsed.is_demo is False
        assert parsed.platform == "la2"
        assert parsed.player_riot_id == "ProADC#LAS"
        assert len(parsed.ally_team) == 5
        assert len(parsed.enemy_team) == 5
        assert parsed.recommendation.my_champion.id == "Jinx"
        assert parsed.recommendation.role == "ADC"
        assert parsed.recommendation.enemy_analysis.ap_damage_pct == 80.0
        assert len(parsed.recommendation.build) == 6
        assert [it.buy_order for it in parsed.recommendation.build] == [1, 2, 3, 4, 5, 6]
        assert parsed.recommendation.build[1].slot_type == "boots"
        # Should recommend Mercury's Treads (3111) against 4 AP + heavy CC
        boots = next(item for item in parsed.recommendation.build if item.slot_type == "boots")
        assert boots.item_id == "3111"


def test_live_endpoint_returns_404_when_not_in_game(
    ddragon_service: DataDragonService,
    async_session_factory,
):
    def riot_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/riot/account/v1/" in url:
            return httpx.Response(200, json={"puuid": "puuid-idle", "gameName": "IdlePlayer", "tagLine": "LAS"})
        if "/lol/spectator/v5/active-games/" in url:
            return httpx.Response(404, json={"status": {"message": "Data not found"}})
        return httpx.Response(404)

    riot = RiotAPIClient(
        api_key="RGAPI-valid-test-key",
        cache=CacheService(redis_url=None),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(riot_handler)),
    )

    with _make_live_test_client(ddragon_service, async_session_factory, riot) as client:
        response = client.get("/api/live/la2/IdlePlayer/LAS")
        assert response.status_code == 404
        assert "no está en una partida activa" in response.json()["detail"].lower()


def test_live_endpoint_returns_503_when_api_key_missing(
    ddragon_service: DataDragonService,
    async_session_factory,
):
    riot_no_key = RiotAPIClient(api_key="", cache=CacheService(redis_url=None))

    with _make_live_test_client(ddragon_service, async_session_factory, riot_no_key) as client:
        response = client.get("/api/live/la2/Anyone/LAS")
        assert response.status_code == 503
        assert "riot_api_key" in response.json()["detail"].lower()


def test_live_endpoint_demo_mode_works_without_api_key(
    ddragon_service: DataDragonService,
    async_session_factory,
):
    riot_no_key = RiotAPIClient(api_key="", cache=CacheService(redis_url=None))

    with _make_live_test_client(ddragon_service, async_session_factory, riot_no_key) as client:
        response = client.get("/api/live/la2/DemoSummoner/LAS?demo=true")
        assert response.status_code == 200
        parsed = LiveGameResponse.model_validate(response.json())

        assert parsed.is_demo is True
        assert parsed.platform == "la2"
        assert parsed.player_riot_id == "DemoSummoner#LAS"
        assert len(parsed.ally_team) == 5
        assert len(parsed.enemy_team) == 5
        assert len(parsed.recommendation.build) == 6
        assert any(p.is_target_player and p.riot_id == "DemoSummoner#LAS" for p in parsed.ally_team)
