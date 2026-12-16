"""Tests for dynamic live_state adaptation in POST /api/recommend and POST /api/clash/analyze."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.schemas.models import ClashAnalyzeResponse, RecommendationResponse


def test_recommend_live_state_adapts_for_fed_ad_assassin_and_owned_items(api_client: TestClient):
    res = api_client.post(
        "/api/recommend",
        json={
            "my_champion": "Ahri",
            "role": "MID",
            "enemy_team": ["Sion", "Amumu", "Zed", "Caitlyn", "Lux"],
            "live_state": {
                "game_time": 1080,
                "my_items": ["6655", "3020"],  # Luden's + Sorcerer's Shoes already bought
                "enemies_live": [
                    {"champion": "Sion", "kills": 1, "deaths": 2, "assists": 3, "level": 11, "items": ["3068"]},
                    {"champion": "Amumu", "kills": 2, "deaths": 2, "assists": 4, "level": 10, "items": []},
                    {"champion": "Zed", "kills": 6, "deaths": 1, "assists": 2, "level": 13, "items": ["3142", "6695"]},
                    {"champion": "Caitlyn", "kills": 2, "deaths": 3, "assists": 2, "level": 10, "items": ["6672"]},
                    {"champion": "Lux", "kills": 0, "deaths": 3, "assists": 5, "level": 9, "items": []},
                ],
            },
        },
    )
    assert res.status_code == 200
    parsed = RecommendationResponse.model_validate(res.json())

    assert parsed.game_time == 1080
    assert [it.buy_order for it in parsed.build] == [1, 2, 3, 4, 5, 6]
    assert parsed.build[0].item_id == "6655" and parsed.build[0].already_owned is True
    assert parsed.build[1].item_id == "3020" and parsed.build[1].already_owned is True

    # Zhonya's Hourglass (3157) should be promoted into the next unowned slot (buy_order 3)
    zhonya = next(it for it in parsed.build if it.item_id == "3157")
    assert zhonya.buy_order == 3
    assert zhonya.live_adapted is True
    assert any("Zed" in alert and "6/1" in alert for alert in parsed.live_alerts)


def test_recommend_live_state_adapts_for_armor_stacking_and_fed_ap(api_client: TestClient):
    res = api_client.post(
        "/api/recommend",
        json={
            "my_champion": "Jinx",
            "role": "ADC",
            "enemy_team": ["Sion", "Amumu", "Ahri", "Caitlyn", "Morgana"],
            "live_state": {
                "game_time": 1320,
                "my_items": ["6672", "3006"],
                "enemies_live": [
                    {"champion": "Sion", "kills": 2, "deaths": 1, "assists": 4, "level": 13, "items": ["3068", "3075"]},
                    {"champion": "Amumu", "kills": 1, "deaths": 2, "assists": 6, "level": 12, "items": ["3110"]},
                    {"champion": "Ahri", "kills": 7, "deaths": 1, "assists": 3, "level": 14, "items": ["6655", "4645"]},
                    {"champion": "Caitlyn", "kills": 2, "deaths": 3, "assists": 2, "level": 12, "items": ["3031"]},
                    {"champion": "Morgana", "kills": 1, "deaths": 2, "assists": 8, "level": 11, "items": []},
                ],
            },
        },
    )
    assert res.status_code == 200
    parsed = RecommendationResponse.model_validate(res.json())

    assert len(parsed.live_alerts) >= 2
    assert any("Ahri" in alert and "7/1" in alert for alert in parsed.live_alerts)
    assert any("Armadura" in alert for alert in parsed.live_alerts)
    assert any(it.live_adapted and "defensive_ap" in it.tags for it in parsed.build)
    assert any(it.live_adapted and "anti_tank" in it.tags for it in parsed.build)


def test_clash_analyze_demo_mode_returns_bans_and_role_picks(api_client: TestClient):
    res = api_client.post("/api/clash/analyze?demo=true")
    assert res.status_code == 200
    parsed = ClashAnalyzeResponse.model_validate(res.json())

    assert parsed.is_demo is True
    assert len(parsed.allies) == 5
    assert len(parsed.enemies) == 5
    assert len(parsed.recommended_bans) == 5

    # Unavailable champions in demo draft (Soraka, LeeSin, Jinx, Aatrox, Amumu) must NOT be suggested as bans
    ban_ids = [b.champion_id for b in parsed.recommended_bans]
    for unavailable in ("Soraka", "LeeSin", "Jinx", "Aatrox", "Amumu"):
        assert unavailable not in ban_ids

    # Enemy Zed OTP (10 games, 80% WR, 680k mastery) should be top priority ban
    assert parsed.recommended_bans[0].champion_id == "Zed"
    assert parsed.recommended_bans[0].target_player == "ZedOnly99#LAS"

    # Ally ADC (Jinx) is already picked -> 4 open roles remaining (TOP, JUNGLE, MID, SUPPORT)
    open_roles = [r.role for r in parsed.recommended_picks]
    assert "ADC" not in open_roles
    assert set(open_roles) == {"TOP", "JUNGLE", "MID", "SUPPORT"}
    for role_rec in parsed.recommended_picks:
        assert 1 <= len(role_rec.options) <= 2
        for opt in role_rec.options:
            assert opt.champion_id not in ("Soraka", "LeeSin", "Jinx", "Aatrox", "Amumu")


def test_clash_analyze_recalculates_when_draft_state_bans_zed(api_client: TestClient):
    res = api_client.post(
        "/api/clash/analyze?demo=true",
        json={
            "draft_state": {
                "ally_bans": ["Soraka", "Zed"],
                "enemy_bans": ["LeeSin", "Ahri"],
                "ally_picks": [{"champion": "Jinx", "role": "ADC"}],
                "enemy_picks": [{"champion": "Aatrox", "role": "TOP"}],
            }
        },
    )
    assert res.status_code == 200
    parsed = ClashAnalyzeResponse.model_validate(res.json())

    ban_ids = [b.champion_id for b in parsed.recommended_bans]
    assert "Zed" not in ban_ids
    assert "Ahri" not in ban_ids

    # Mid pick options should exclude banned Ahri
    mid_rec = next(r for r in parsed.recommended_picks if r.role == "MID")
    assert all(opt.champion_id != "Ahri" for opt in mid_rec.options)
