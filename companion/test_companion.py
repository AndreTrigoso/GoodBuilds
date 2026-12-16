"""Unit tests for GoodBuilds Companion LCU/Live Client parsers and HTTP bridge."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Allow running pytest from repo root or companion/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent))

from companion import (  # noqa: E402
    create_companion_app,
    map_lcu_position,
    parse_champ_select_session,
    parse_live_client_data,
    parse_lockfile,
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


def test_parse_champ_select_session():
    champ_map = {
        222: "Jinx",
        122: "Darius",
        32: "Amumu",
        238: "Zed",
        51: "Caitlyn",
        25: "Morgana",
    }
    session = {
        "localPlayerCellId": 3,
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
        "actions": [],
    }

    result = parse_champ_select_session(session, champ_map)
    assert result["phase"] == "ChampSelect"
    assert result["my_champion"] == "Jinx"
    assert result["my_role"] == "ADC"
    # Sorted by standard lane order TOP -> JUNGLE -> MID -> ADC -> SUPPORT
    assert result["enemies"] == ["Darius", "Amumu", "Zed", "Caitlyn", "Morgana"]


def test_parse_live_client_data():
    payload = {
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
                "summonerSpells": {
                    "summonerSpellOne": {"displayName": "Flash"},
                    "summonerSpellTwo": {"displayName": "Smite"},
                },
            },
            {
                "riotId": "EnemySup#LAS",
                "team": "CHAOS",
                "championName": "Morgana",
                "rawChampionName": "game_character_displayname_Morgana",
                "position": "UTILITY",
            },
            {
                "riotId": "EnemyTop#LAS",
                "team": "CHAOS",
                "championName": "Dr. Mundo",
                "rawChampionName": "game_character_displayname_DrMundo",
                "position": "TOP",
            },
            {
                "riotId": "EnemyMid#LAS",
                "team": "CHAOS",
                "championName": "Ahri",
                "rawChampionName": "game_character_displayname_Ahri",
                "position": "MIDDLE",
            },
            {
                "riotId": "EnemyJg#LAS",
                "team": "CHAOS",
                "championName": "Amumu",
                "rawChampionName": "game_character_displayname_Amumu",
                "position": "JUNGLE",
            },
            {
                "riotId": "EnemyBot#LAS",
                "team": "CHAOS",
                "championName": "Jinx",
                "rawChampionName": "game_character_displayname_Jinx",
                "position": "BOTTOM",
            },
        ],
    }

    result = parse_live_client_data(payload)
    assert result["phase"] == "InProgress"
    assert result["my_champion"] == "LeeSin"
    assert result["my_role"] == "JUNGLE"
    assert result["enemies"] == ["DrMundo", "Amumu", "Ahri", "Jinx", "Morgana"]


def test_companion_status_endpoint_and_cors():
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
        assert body["phase"] in ("None", "ChampSelect", "InProgress")
        assert isinstance(body["enemies"], list)

        preflight = client.options(
            "/status",
            headers={
                "Origin": "https://good-builds.vercel.app",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Private-Network": "true",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-private-network") == "true"
