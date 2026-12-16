"""Unit tests for GoodBuilds Companion LCU/Live Client parsers, draft/live state, and /scout."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from companion import (  # noqa: E402
    CompanionState,
    LockfileInfo,
    create_companion_app,
    map_lcu_position,
    parse_champ_select_session,
    parse_live_client_data,
    parse_lockfile,
    parse_masteries,
    parse_match_history,
    parse_ranked_stats,
)


def test_parse_lockfile_valid_and_invalid():
    parsed = parse_lockfile("LeagueClient:12345:54321:secretPass:https")
    assert parsed is not None
    assert parsed.name == "LeagueClient"
    assert parsed.pid == 12345
    assert parsed.port == 54321
    assert parsed.password == "secretPass"
    assert parsed.base_url == "https://127.0.0.1:54321"

    assert parse_lockfile("") is None
    assert parse_lockfile("invalid:content") is None
    assert parse_lockfile("LeagueClient:notanint:54321:pw:https") is None


def test_map_lcu_position():
    assert map_lcu_position("top") == "TOP"
    assert map_lcu_position("jungle") == "JUNGLE"
    assert map_lcu_position("middle") == "MID"
    assert map_lcu_position("bottom") == "ADC"
    assert map_lcu_position("utility") == "SUPPORT"
    assert map_lcu_position("") is None


def test_parse_champ_select_session_includes_draft_state():
    champ_map = {
        222: "Jinx",
        122: "Darius",
        32: "Amumu",
        238: "Zed",
        51: "Caitlyn",
        25: "Morgana",
        103: "Ahri",
        350: "Yuumi",
    }
    session = {
        "localPlayerCellId": 3,
        "bans": {
            "myTeamBans": [350],
            "theirTeamBans": [103],
        },
        "myTeam": [
            {"cellId": 0, "championId": 122, "assignedPosition": "top"},
            {"cellId": 3, "championId": 0, "championPickIntent": 222, "assignedPosition": "bottom"},
        ],
        "theirTeam": [
            {"cellId": 9, "championId": 25, "assignedPosition": "utility"},
            {"cellId": 5, "championId": 122, "assignedPosition": "top"},
            {"cellId": 7, "championId": 238, "assignedPosition": "middle"},
            {"cellId": 6, "championId": 32, "assignedPosition": "jungle"},
            {"cellId": 8, "championId": 51, "assignedPosition": "bottom"},
        ],
        "actions": [
            [
                {"type": "ban", "actorCellId": 0, "championId": 238, "completed": True},
            ]
        ],
    }

    result = parse_champ_select_session(session, champ_map)
    assert result["phase"] == "ChampSelect"
    assert result["my_champion"] == "Jinx"
    assert result["my_role"] == "ADC"
    assert result["enemies"] == ["Darius", "Amumu", "Zed", "Caitlyn", "Morgana"]

    draft = result["draft_state"]
    assert draft is not None
    assert draft["ally_bans"] == ["Yuumi", "Zed"]
    assert draft["enemy_bans"] == ["Ahri"]
    assert len(draft["ally_picks"]) == 2
    assert len(draft["enemy_picks"]) == 5
    assert draft["my_champion"] == "Jinx"
    assert draft["my_role"] == "ADC"


def test_parse_live_client_data_includes_live_state_kda_and_items():
    payload = {
        "gameData": {"gameTime": 1142.8},
        "activePlayer": {
            "riotId": "Andre#LAS",
            "riotIdGameName": "Andre",
        },
        "allPlayers": [
            {
                "riotId": "Andre#LAS",
                "team": "ORDER",
                "championName": "Lee Sin",
                "rawChampionName": "game_character_displayname_LeeSin",
                "position": "",
                "level": 11,
                "items": [
                    {"itemID": 6692, "slot": 0},
                    {"itemID": 3047, "slot": 1},
                    {"itemID": 3364, "slot": 6},  # Trinket must be excluded
                ],
                "summonerSpells": {
                    "summonerSpellOne": {"displayName": "Flash"},
                    "summonerSpellTwo": {"displayName": "Smite"},
                },
            },
            {
                "riotId": "EnemyMid#LAS",
                "team": "CHAOS",
                "championName": "Zed",
                "rawChampionName": "game_character_displayname_Zed",
                "position": "MIDDLE",
                "level": 13,
                "scores": {"kills": 7, "deaths": 1, "assists": 2},
                "items": [{"itemID": 3142, "slot": 0}, {"itemID": 6695, "slot": 1}],
            },
            {
                "riotId": "EnemyTop#LAS",
                "team": "CHAOS",
                "championName": "Dr. Mundo",
                "rawChampionName": "game_character_displayname_DrMundo",
                "position": "TOP",
                "level": 12,
                "scores": {"kills": 2, "deaths": 2, "assists": 4},
                "items": [{"itemID": 3075, "slot": 0}],
            },
        ],
    }

    result = parse_live_client_data(payload)
    assert result["phase"] == "InProgress"
    assert result["my_champion"] == "LeeSin"
    assert result["my_role"] == "JUNGLE"
    assert result["enemies"] == ["DrMundo", "Zed"]

    live_state = result["live_state"]
    assert live_state is not None
    assert live_state["game_time"] == 1142
    assert live_state["my_items"] == ["6692", "3047"]
    assert len(live_state["enemies_live"]) == 2
    zed_live = next(e for e in live_state["enemies_live"] if e["champion"] == "Zed")
    assert zed_live["kills"] == 7
    assert zed_live["deaths"] == 1
    assert zed_live["items"] == ["3142", "6695"]


def test_parse_scouting_parsers_rank_masteries_and_history():
    champ_map = {238: "Zed", 103: "Ahri", 157: "Yasuo"}

    rank = parse_ranked_stats(
        {
            "queueMap": {
                "RANKED_SOLO_5x5": {
                    "tier": "EMERALD",
                    "division": "II",
                    "leaguePoints": 64,
                    "wins": 45,
                    "losses": 35,
                }
            }
        }
    )
    assert rank == {"tier": "EMERALD", "division": "II", "lp": 64, "wins": 45, "losses": 35}

    now_sec = 1_750_000_000.0
    three_days_ago_ms = int((now_sec - (3 * 86400 + 100)) * 1000)
    masteries = parse_masteries(
        [
            {"championId": 103, "championPoints": 120_000, "championLevel": 10, "lastPlayTime": three_days_ago_ms},
            {"championId": 238, "championPoints": 450_000, "championLevel": 32, "lastPlayTime": three_days_ago_ms},
        ],
        champ_map,
        now_ts=now_sec,
    )
    assert masteries[0]["champion"] == "Zed"
    assert masteries[0]["points"] == 450_000
    assert masteries[0]["last_played_days_ago"] == 3

    history = parse_match_history(
        {
            "games": {
                "games": [
                    {"participants": [{"championId": 238, "stats": {"win": True}}]},
                    {"participants": [{"championId": 238, "stats": {"win": True}}]},
                    {"participants": [{"championId": 238, "stats": {"win": False}}]},
                    {"participants": [{"championId": 103, "stats": {"win": True}}]},
                ]
            }
        },
        champ_map,
    )
    assert history[0] == {"champion": "Zed", "games": 3, "wins": 2, "winrate": 66.7}
    assert history[1] == {"champion": "Ahri", "games": 1, "wins": 1, "winrate": 100.0}


@pytest.mark.asyncio
async def test_scout_players_caches_and_isolates_missing_players():
    calls = 0

    def lcu_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        path = request.url.path
        if path == "/lol-summoner/v1/alias/lookup":
            if request.url.params.get("gameName") == "FoundPlayer":
                return httpx.Response(200, json={"puuid": "puuid-1"})
            return httpx.Response(404)
        if path == "/lol-summoner/v1/summoners":
            return httpx.Response(404)
        if path.endswith("/ranked-stats/puuid-1"):
            return httpx.Response(
                200,
                json={"queueMap": {"RANKED_SOLO_5x5": {"tier": "DIAMOND", "division": "IV", "leaguePoints": 22, "wins": 30, "losses": 20}}},
            )
        if path.endswith("/puuid-1/champion-mastery"):
            return httpx.Response(
                200,
                json=[{"championId": 238, "championPoints": 310_000, "championLevel": 25, "lastPlayTime": 1_740_000_000_000}],
            )
        if path.endswith("/puuid-1/matches"):
            return httpx.Response(
                200,
                json={"games": {"games": [{"participants": [{"championId": 238, "stats": {"win": True}}]}]}},
            )
        return httpx.Response(404)

    comp_state = CompanionState()
    comp_state.champion_id_map = {238: "Zed"}
    fake_lf = LockfileInfo("LeagueClient", 1, 50000, "pw", "https")
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(lcu_handler))

    res = await comp_state.scout_players(
        ["FoundPlayer#LAS", "Ghost#LAS"],
        external_client=mock_client,
        lockfile_override=fake_lf,
    )
    assert res["client_detected"] is True
    assert len(res["players"]) == 2
    assert res["players"][0]["error"] is None
    assert res["players"][0]["rank"]["tier"] == "DIAMOND"
    assert res["players"][0]["masteries"][0]["champion"] == "Zed"
    assert res["players"][0]["recent_champs"][0]["champion"] == "Zed"
    assert res["players"][1]["error"] is not None

    # Second call for FoundPlayer#LAS must hit 15-min cache (zero new HTTP calls)
    calls_before = calls
    cached_res = await comp_state.scout_players(
        ["FoundPlayer#LAS"],
        external_client=mock_client,
        lockfile_override=fake_lf,
    )
    assert cached_res["players"][0]["rank"]["tier"] == "DIAMOND"
    assert calls == calls_before


def test_companion_status_and_pna_preflight():
    app = create_companion_app(enable_poller=False)
    with TestClient(app) as client:
        res = client.get(
            "/status",
            headers={"Origin": "https://good-builds.vercel.app"},
        )
        assert res.status_code == 200
        assert res.headers.get("access-control-allow-origin") == "https://good-builds.vercel.app"
        body = res.json()
        assert body["connected"] is True
        assert "draft_state" in body
        assert "live_state" in body

        preflight = client.options(
            "/scout",
            headers={
                "Origin": "https://good-builds.vercel.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Private-Network": "true",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-private-network") == "true"
