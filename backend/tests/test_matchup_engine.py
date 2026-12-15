"""Unit and API integration tests for the Laning Phase & Jungle Pathing engine."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.schemas.models import (
    ChampionProfile,
    JungleMatchupGuide,
    LaneMatchupGuide,
    LiveGameResponse,
    RecommendationResponse,
)
from app.services.ddragon import DataDragonService
from app.services.matchup_engine import build_matchup_guide


@pytest.mark.asyncio
async def test_mid_lane_matchup_ahri_vs_zed(ddragon_service: DataDragonService):
    patch = await ddragon_service.get_latest_version()
    ahri = await ddragon_service.get_champion_profile("Ahri", patch=patch)
    enemies = [
        await ddragon_service.get_champion_profile(c, patch=patch)
        for c in ["Sion", "Amumu", "Zed", "Caitlyn", "Lux"]
    ]

    guide = build_matchup_guide(my_champion=ahri, role="MID", enemy_profiles=enemies)
    assert isinstance(guide, LaneMatchupGuide)
    assert guide.mode == "lane"
    assert guide.lane_opponent.id == "Zed"
    assert "W" in guide.engage_window.ability_name
    assert "Sombra" in guide.engage_window.ability_name
    assert guide.early_stance == "Agresivo"  # Ranged Ahri pressure vs Melee Zed early
    assert len(guide.key_tips) == 3


@pytest.mark.asyncio
async def test_top_lane_matchup_stance_symmetry(ddragon_service: DataDragonService):
    patch = await ddragon_service.get_latest_version()
    darius = await ddragon_service.get_champion_profile("Darius", patch=patch)
    malphite = await ddragon_service.get_champion_profile("Malphite", patch=patch)
    others = [
        await ddragon_service.get_champion_profile(c, patch=patch)
        for c in ["Amumu", "Ahri", "Jinx", "Morgana"]
    ]

    darius_guide = build_matchup_guide(
        my_champion=darius,
        role="TOP",
        enemy_profiles=[malphite, *others],
    )
    assert isinstance(darius_guide, LaneMatchupGuide)
    assert darius_guide.early_stance == "Agresivo"
    assert darius_guide.lane_opponent.id == "Malphite"

    malphite_guide = build_matchup_guide(
        my_champion=malphite,
        role="TOP",
        enemy_profiles=[darius, *others],
    )
    assert isinstance(malphite_guide, LaneMatchupGuide)
    assert malphite_guide.early_stance == "Pasivo / Escalar"
    assert malphite_guide.lane_opponent.id == "Darius"
    assert "Aprehender" in malphite_guide.engage_window.ability_name


@pytest.mark.asyncio
async def test_jungle_matchup_lee_sin_vs_amumu_and_reverse(ddragon_service: DataDragonService):
    patch = await ddragon_service.get_latest_version()
    lee = await ddragon_service.get_champion_profile("LeeSin", patch=patch)
    amumu = await ddragon_service.get_champion_profile("Amumu", patch=patch)
    others = [
        await ddragon_service.get_champion_profile(c, patch=patch)
        for c in ["Sion", "Ahri", "Jinx", "Morgana"]
    ]

    # Lee Sin vs Amumu (slot index 1 = JUNGLE)
    lee_guide = build_matchup_guide(
        my_champion=lee,
        role="JUNGLE",
        enemy_profiles=[others[0], amumu, others[1], others[2], others[3]],
    )
    assert isinstance(lee_guide, JungleMatchupGuide)
    assert lee_guide.mode == "jungle"
    assert lee_guide.enemy_jungler.id == "Amumu"
    assert len(lee_guide.route_steps) >= 4
    assert "Blue" in lee_guide.enemy_usual_start
    assert lee_guide.scuttle_verdict == "Pelear 1v1"

    # Reverse: Amumu vs Lee Sin -> Cross-Map
    amumu_guide = build_matchup_guide(
        my_champion=amumu,
        role="JUNGLE",
        enemy_profiles=[others[0], lee, others[1], others[2], others[3]],
    )
    assert isinstance(amumu_guide, JungleMatchupGuide)
    assert amumu_guide.enemy_jungler.id == "LeeSin"
    assert "Full Clear" in amumu_guide.optimal_pathing
    assert len(amumu_guide.route_steps) >= 6
    assert amumu_guide.scuttle_verdict == "Cross-Map (Evitar 1v1)"


def test_uncurated_champion_fallback_for_lane_and_jungle():
    custom_assassin = ChampionProfile(
        id="CustomShade",
        name="CustomShade",
        tags=["Assassin"],
        damage_type="AD",
    )
    custom_mage = ChampionProfile(
        id="CustomArcane",
        name="CustomArcane",
        tags=["Mage"],
        damage_type="AP",
        has_heavy_cc=True,
    )
    enemies = [custom_mage] * 5

    lane_guide = build_matchup_guide(
        my_champion=custom_assassin,
        role="MID",
        enemy_profiles=enemies,
    )
    assert isinstance(lane_guide, LaneMatchupGuide)
    assert lane_guide.engage_window.ability_name
    assert len(lane_guide.key_tips) >= 2

    jg_guide = build_matchup_guide(
        my_champion=custom_assassin,
        role="JUNGLE",
        enemy_profiles=enemies,
    )
    assert isinstance(jg_guide, JungleMatchupGuide)
    assert len(jg_guide.route_steps) >= 4
    assert jg_guide.enemy_usual_start


def test_api_recommend_and_live_include_matchup_guide(api_client: TestClient):
    # 1. Lane request via POST /api/recommend (MID vs Zed)
    res_mid = api_client.post(
        "/api/recommend",
        json={
            "my_champion": "Ahri",
            "role": "MID",
            "enemy_team": ["Darius", "Amumu", "Zed", "Jinx", "Morgana"],
        },
    )
    assert res_mid.status_code == 200
    parsed_mid = RecommendationResponse.model_validate(res_mid.json())
    assert parsed_mid.matchup_guide is not None
    assert parsed_mid.matchup_guide.mode == "lane"
    assert parsed_mid.matchup_guide.lane_opponent.id == "Zed"

    # 2. Jungle request via POST /api/recommend (JUNGLE vs Amumu)
    res_jg = api_client.post(
        "/api/recommend",
        json={
            "my_champion": "LeeSin",
            "role": "JUNGLE",
            "enemy_team": ["Darius", "Amumu", "Ahri", "Jinx", "Morgana"],
        },
    )
    assert res_jg.status_code == 200
    parsed_jg = RecommendationResponse.model_validate(res_jg.json())
    assert parsed_jg.matchup_guide is not None
    assert parsed_jg.matchup_guide.mode == "jungle"
    assert parsed_jg.matchup_guide.enemy_jungler.id == "Amumu"
    assert len(parsed_jg.matchup_guide.route_steps) >= 4

    # 3. Live Demo endpoint also returns matchup_guide
    res_live = api_client.get("/api/live/la2/DemoPlayer/LAS?demo=true")
    assert res_live.status_code == 200
    parsed_live = LiveGameResponse.model_validate(res_live.json())
    assert parsed_live.recommendation.matchup_guide is not None
    assert parsed_live.recommendation.matchup_guide.mode == "lane"
    assert parsed_live.recommendation.matchup_guide.lane_opponent.id == "Jhin"
