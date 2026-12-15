"""Tests for similarity-based hybrid recommender and Challenger ETL / --seed-demo."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import func, select

from app.engine.recommender import (
    SituationalRecommender,
    analyze_enemy_comp,
    compute_comp_similarity,
)
from app.models.pro_match import ProMatchSnapshot
from app.scripts.ingest_pro_matches import ingest_challenger_matches, seed_demo_matches
from app.services.cache import CacheService
from app.services.ddragon import DataDragonService
from app.services.riot_client import RiotAPIClient


@pytest.mark.asyncio
async def test_comp_similarity_scoring(ddragon_service: DataDragonService):
    patch = await ddragon_service.get_latest_version()
    ap_cc_enemies = [
        await ddragon_service.get_champion_profile(c, patch=patch)
        for c in ["Malphite", "Amumu", "Lissandra", "Jhin", "Morgana"]
    ]
    analysis = analyze_enemy_comp(ap_cc_enemies)

    # Identical enemy profile -> similarity 1.0
    sim_identical = compute_comp_similarity(
        analysis,
        {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 2, "healers": 0, "cc_score": 4, "shields": 2},
    )
    assert sim_identical == 1.0

    # Closely matching enemy profile -> similarity >= 0.70
    sim_close = compute_comp_similarity(
        analysis,
        {"ad_ratio": 0.3, "ap_ratio": 0.7, "tanks": 1, "healers": 0, "cc_score": 3, "shields": 1},
    )
    assert sim_close >= 0.70

    # Opposite enemy profile (Full AD + heavy healers, low CC) -> similarity < 0.70
    sim_opposite = compute_comp_similarity(
        analysis,
        {"ad_ratio": 1.0, "ap_ratio": 0.0, "tanks": 0, "healers": 4, "cc_score": 1, "shields": 0},
    )
    assert sim_opposite < 0.70


@pytest.mark.asyncio
async def test_hybrid_recommender_uses_challenger_data_or_falls_back(ddragon_service: DataDragonService):
    recommender = SituationalRecommender()
    patch = await ddragon_service.get_latest_version()
    items = await ddragon_service.get_tagged_items(patch=patch)
    jinx = await ddragon_service.get_champion_profile("Jinx", patch=patch)
    ap_cc_enemies = [
        await ddragon_service.get_champion_profile(c, patch=patch)
        for c in ["Malphite", "Amumu", "Lissandra", "Jhin", "Morgana"]
    ]

    # Case 1: No DB snapshots -> situational_engine fallback
    res_empty = recommender.recommend(
        patch=patch,
        my_champion=jinx,
        role="ADC",
        enemy_profiles=ap_cc_enemies,
        items=items,
        pro_snapshots=[],
    )
    assert res_empty.source == "situational_engine"
    assert res_empty.sample_size == 0

    # Case 2: Snapshots exist, but all are dissimilar (< 0.70) -> situational_engine fallback
    dissimilar_snaps = [
        ProMatchSnapshot(
            match_id=f"KR_DISSIM_{i}",
            patch=patch,
            champion_id="Jinx",
            role="ADC",
            enemy_profile_json={"ad_ratio": 1.0, "ap_ratio": 0.0, "tanks": 0, "healers": 4, "cc_score": 0, "shields": 0},
            items_json=["3031", "6672", "3006", "3033", "3046", "6676"],
            win=True,
        )
        for i in range(5)
    ]
    res_dissimilar = recommender.recommend(
        patch=patch,
        my_champion=jinx,
        role="ADC",
        enemy_profiles=ap_cc_enemies,
        items=items,
        pro_snapshots=dissimilar_snaps,
    )
    assert res_dissimilar.source == "situational_engine"
    assert res_dissimilar.sample_size == 0

    # Case 3: >= 3 similar snapshots (similarity >= 0.70) -> challenger_data
    similar_snaps = [
        ProMatchSnapshot(
            match_id=f"KR_SIM_{i}",
            patch=patch,
            champion_id="Jinx",
            role="ADC",
            enemy_profile_json={"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 2, "healers": 0, "cc_score": 4, "shields": 2},
            items_json=["3031", "6672", "3111", "3139", "3156", "3036"],
            win=True,
        )
        for i in range(3)
    ]
    res_challenger = recommender.recommend(
        patch=patch,
        my_champion=jinx,
        role="ADC",
        enemy_profiles=ap_cc_enemies,
        items=items,
        pro_snapshots=similar_snaps,
    )
    assert res_challenger.source == "challenger_data"
    assert res_challenger.sample_size == 3
    assert res_challenger.avg_similarity is not None and res_challenger.avg_similarity >= 0.90
    assert any("Challenger/GM" in item.reason for item in res_challenger.build)


@pytest.mark.asyncio
async def test_seed_demo_populates_and_is_idempotent(
    async_session_factory,
    ddragon_service: DataDragonService,
):
    async with async_session_factory() as session:
        first_run = await seed_demo_matches(session, ddragon_service)
        assert first_run["total_scenarios"] >= 40
        assert first_run["inserted"] == first_run["total_scenarios"]
        assert first_run["updated"] == 0

        total_rows = (await session.execute(select(func.count(ProMatchSnapshot.id)))).scalar_one()
        assert total_rows == first_run["total_scenarios"]

        # Running seed again should upsert (0 new inserts, no duplicates)
        second_run = await seed_demo_matches(session, ddragon_service)
        assert second_run["inserted"] == 0
        assert second_run["updated"] == first_run["total_scenarios"]

        total_rows_after = (await session.execute(select(func.count(ProMatchSnapshot.id)))).scalar_one()
        assert total_rows_after == total_rows

        # Verify Jinx seeded rows activate `challenger_data` via hybrid recommender
        jinx_snaps = list(
            (await session.execute(select(ProMatchSnapshot).where(ProMatchSnapshot.champion_id == "Jinx"))).scalars().all()
        )
        assert len(jinx_snaps) >= 9

        patch = await ddragon_service.get_latest_version()
        items = await ddragon_service.get_tagged_items(patch=patch)
        jinx = await ddragon_service.get_champion_profile("Jinx", patch=patch)
        healer_enemies = [
            await ddragon_service.get_champion_profile(c, patch=patch)
            for c in ["Aatrox", "Warwick", "Vladimir", "Caitlyn", "Soraka"]
        ]
        rec = SituationalRecommender().recommend(
            patch=patch,
            my_champion=jinx,
            role="ADC",
            enemy_profiles=healer_enemies,
            items=items,
            pro_snapshots=jinx_snaps,
        )
        assert rec.source == "challenger_data"
        assert rec.sample_size >= 3


@pytest.mark.asyncio
async def test_challenger_etl_ingests_mocked_match_and_filters_trinkets(
    async_session_factory,
    ddragon_service: DataDragonService,
):
    mock_match_payload = {
        "metadata": {"matchId": "KR_90001"},
        "info": {
            "gameDuration": 1850,
            "gameVersion": "15.24.640.1234",
            "participants": [
                # Team 100
                {"teamId": 100, "teamPosition": "TOP", "championName": "Darius", "win": True, "item0": 3078, "item1": 3071, "item2": 3047, "item3": 6333, "item4": 0, "item5": 0, "item6": 3340},
                {"teamId": 100, "teamPosition": "JUNGLE", "championName": "JarvanIV", "win": True, "item0": 3071, "item1": 3047, "item2": 6333, "item3": 3026, "item4": 0, "item5": 0, "item6": 3364},
                {"teamId": 100, "teamPosition": "MIDDLE", "championName": "Ahri", "win": True, "item0": 6655, "item1": 4645, "item2": 3020, "item3": 3157, "item4": 0, "item5": 0, "item6": 3340},
                {"teamId": 100, "teamPosition": "BOTTOM", "championName": "Jinx", "win": True, "item0": 3031, "item1": 6672, "item2": 3111, "item3": 3139, "item4": 2003, "item5": 0, "item6": 3363},
                {"teamId": 100, "teamPosition": "UTILITY", "championName": "Lulu", "win": True, "item0": 6617, "item1": 3222, "item2": 3158, "item3": 0, "item4": 0, "item5": 0, "item6": 3364},
                # Team 200
                {"teamId": 200, "teamPosition": "TOP", "championName": "Malphite", "win": False, "item0": 3068, "item1": 3075, "item2": 3047, "item3": 0, "item4": 0, "item5": 0, "item6": 3340},
                {"teamId": 200, "teamPosition": "JUNGLE", "championName": "Amumu", "win": False, "item0": 3068, "item1": 2504, "item2": 3111, "item3": 0, "item4": 0, "item5": 0, "item6": 3364},
                {"teamId": 200, "teamPosition": "MIDDLE", "championName": "Lissandra", "win": False, "item0": 6655, "item1": 3157, "item2": 3020, "item3": 0, "item4": 0, "item5": 0, "item6": 3340},
                {"teamId": 200, "teamPosition": "BOTTOM", "championName": "Jhin", "win": False, "item0": 6676, "item1": 3031, "item2": 3006, "item3": 0, "item4": 0, "item5": 0, "item6": 3363},
                {"teamId": 200, "teamPosition": "UTILITY", "championName": "Morgana", "win": False, "item0": 3157, "item1": 3165, "item2": 3020, "item3": 0, "item4": 0, "item5": 0, "item6": 3364},
            ],
        },
    }

    def riot_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/lol/league/v4/challengerleagues/" in url:
            return httpx.Response(200, json={"entries": [{"puuid": "puuid-kr-1", "leaguePoints": 1500}]})
        if "/lol/match/v5/matches/by-puuid/" in url:
            return httpx.Response(200, json=["KR_90001"])
        if "/lol/match/v5/matches/KR_90001" in url:
            return httpx.Response(200, json=mock_match_payload)
        return httpx.Response(404)

    riot = RiotAPIClient(
        api_key="RGAPI-test-key",
        cache=CacheService(redis_url=None),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(riot_handler)),
    )

    async with async_session_factory() as session:
        summary = await ingest_challenger_matches(
            session,
            riot,
            ddragon_service,
            platform="kr",
            players=1,
            matches_per_player=1,
        )
        assert summary["matches_processed"] == 1
        assert summary["inserted"] == 10

        jinx_row = (
            await session.execute(
                select(ProMatchSnapshot).where(
                    ProMatchSnapshot.match_id == "KR_90001",
                    ProMatchSnapshot.champion_id == "Jinx",
                )
            )
        ).scalar_one()

        assert jinx_row.role == "ADC"
        assert jinx_row.win is True
        # Health potion (2003) and trinket (3363) must be filtered out
        assert "2003" not in jinx_row.items_json
        assert "3363" not in jinx_row.items_json
        assert jinx_row.items_json == ["3031", "6672", "3111", "3139"]
        assert jinx_row.enemy_profile_json["ap_ratio"] == 0.8
        assert jinx_row.enemy_profile_json["cc_score"] >= 4
