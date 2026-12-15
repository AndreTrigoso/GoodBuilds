"""Integration tests for GoodBuilds REST API endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.pro_match import ProMatchSnapshot
from app.schemas.models import (
    ChampionSummary,
    HealthResponse,
    PresetScenario,
    RecommendationResponse,
)


def test_health_endpoint(api_client: TestClient):
    response = api_client.get("/api/health")
    assert response.status_code == 200
    parsed = HealthResponse.model_validate(response.json())
    assert parsed.ddragon_patch == "15.24.1"
    assert "memory_fallback" in parsed.redis_status


def test_champions_endpoint(api_client: TestClient):
    response = api_client.get("/api/champions")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 15
    champs = [ChampionSummary.model_validate(entry) for entry in data]
    jinx = next(c for c in champs if c.id == "Jinx")
    assert jinx.icon_url.endswith("/cdn/15.24.1/img/champion/Jinx.png")


def test_presets_endpoint_and_end_to_end_recommendations(api_client: TestClient):
    response = api_client.get("/api/presets")
    assert response.status_code == 200
    raw_presets = response.json()
    assert len(raw_presets) == 3

    presets = [PresetScenario.model_validate(item) for item in raw_presets]
    for preset in presets:
        rec_response = api_client.post(
            "/api/recommend",
            json={
                "my_champion": preset.my_champion,
                "role": preset.role,
                "enemy_team": preset.enemy_team,
            },
        )
        assert rec_response.status_code == 200
        rec = RecommendationResponse.model_validate(rec_response.json())
        assert len(rec.build) == 6
        assert [item.buy_order for item in rec.build] == [1, 2, 3, 4, 5, 6]
        assert rec.build[1].slot_type == "boots"
        assert all(item.icon_url.startswith("https://ddragon.leagueoflegends.com/cdn/15.24.1/img/item/") for item in rec.build)
        assert all(len(item.reason) > 10 for item in rec.build)


def test_recommend_endpoint_schema_and_validation(api_client: TestClient):
    # Valid recommendation request
    response = api_client.post(
        "/api/recommend",
        json={
            "my_champion": "Jinx",
            "role": "ADC",
            "enemy_team": ["Aatrox", "Warwick", "Vladimir", "Caitlyn", "Soraka"],
        },
    )
    assert response.status_code == 200
    parsed = RecommendationResponse.model_validate(response.json())
    assert parsed.patch == "15.24.1"
    assert parsed.source == "situational_engine"
    assert parsed.sample_size == 0
    assert len(parsed.build) == 6
    assert any("anti_heal" in item.tags for item in parsed.build)

    # Invalid enemy team length (must be 5)
    bad_len = api_client.post(
        "/api/recommend",
        json={"my_champion": "Jinx", "role": "ADC", "enemy_team": ["Aatrox", "Soraka"]},
    )
    assert bad_len.status_code == 422

    # Unknown champion name
    unknown_champ = api_client.post(
        "/api/recommend",
        json={
            "my_champion": "NoExisteChamp",
            "role": "ADC",
            "enemy_team": ["Aatrox", "Warwick", "Vladimir", "Caitlyn", "Soraka"],
        },
    )
    assert unknown_champ.status_code == 400


@pytest.mark.asyncio
async def test_recommend_prioritizes_pro_match_snapshots_when_available(
    api_client: TestClient,
    async_session_factory,
):
    # Seed 6 Challenger/GM snapshots matching Jinx ADC vs heavy AP + CC
    async with async_session_factory() as session:
        for idx in range(6):
            session.add(
                ProMatchSnapshot(
                    match_id=f"LA2_999900{idx}",
                    patch="15.24.1",
                    champion_id="Jinx",
                    role="ADC",
                    enemy_profile_json={
                        "ap_damage_pct": 80.0,
                        "ad_damage_pct": 20.0,
                        "tank_count": 2,
                        "heavy_heal_count": 0,
                        "cc_count": 4,
                    },
                    items_json=["3031", "6672", "3111", "3139", "3156", "3036"],
                    win=True,
                )
            )
        await session.commit()

    response = api_client.post(
        "/api/recommend",
        json={
            "my_champion": "Jinx",
            "role": "ADC",
            "enemy_team": ["Malphite", "Amumu", "Lissandra", "Jhin", "Morgana"],
        },
    )
    assert response.status_code == 200
    parsed = RecommendationResponse.model_validate(response.json())
    assert parsed.source == "challenger_data"
    assert parsed.sample_size == 6
    assert parsed.avg_similarity is not None and parsed.avg_similarity >= 0.70
    assert any("Challenger/GM" in item.reason for item in parsed.build)
