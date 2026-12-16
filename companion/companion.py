"""GoodBuilds Companion (v1.0) — Local League of Legends LCU, Live Client & Clash Scout bridge.

Detects active Champ Select (via League Client LCU lockfile), active games
(via Riot's local Live Client Data API at https://127.0.0.1:2999), and scouts
SoloQ rank, top masteries, and recent ~20 matches directly from the local LCU API
without requiring a RIOT_API_KEY.

Exposes a lightweight HTTP bridge at http://127.0.0.1:4747:
  - GET  /status  (phase, draft_state, live_state, my_champion, my_role, enemies)
  - POST /scout   (scouts a list of Riot IDs via LCU with 15-min in-memory cache)
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Literal
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
import httpx
from pydantic import BaseModel, Field
import uvicorn

COMPANION_VERSION = "1.0.0"
COMPANION_HOST = "127.0.0.1"
COMPANION_PORT = 4747
POLL_INTERVAL_SECONDS = 2.0
SCOUT_CACHE_TTL_SECONDS = 900  # 15 minutes

LIVE_CLIENT_URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"
DDRAGON_BASE = "https://ddragon.leagueoflegends.com"

ALLOWED_ORIGINS = [
    "https://good-builds.vercel.app",
    "https://goodbuilds.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
]

DEFAULT_LOCKFILE_PATHS = [
    Path(r"C:\Riot Games\League of Legends\lockfile"),
    Path(r"D:\Riot Games\League of Legends\lockfile"),
    Path(r"E:\Riot Games\League of Legends\lockfile"),
    Path(r"C:\Program Files\Riot Games\League of Legends\lockfile"),
]

GamePhase = Literal["None", "ChampSelect", "InProgress"]

_LCU_ROLE_MAP: dict[str, str] = {
    "top": "TOP",
    "jungle": "JUNGLE",
    "middle": "MID",
    "mid": "MID",
    "bottom": "ADC",
    "bot": "ADC",
    "adc": "ADC",
    "utility": "SUPPORT",
    "support": "SUPPORT",
}

_ROLE_SORT_ORDER: dict[str, int] = {
    "TOP": 0,
    "JUNGLE": 1,
    "MID": 2,
    "ADC": 3,
    "SUPPORT": 4,
}

_RAW_CHAMP_PREFIX_RE = re.compile(r"^game_character_displayname_", re.IGNORECASE)
_INSTALL_DIR_RE = re.compile(r'"--install-directory=([^"]+)"|--install-directory=(\S+)')

logger = logging.getLogger("goodbuilds.companion")


class ScoutRequest(BaseModel):
    """Input payload for POST /scout."""

    players: list[str] = Field(default_factory=list, max_length=15)


@dataclass(frozen=True)
class LockfileInfo:
    """Parsed League of Legends client lockfile credentials."""

    name: str
    pid: int
    port: int
    password: str
    protocol: str

    @property
    def base_url(self) -> str:
        return f"{self.protocol}://127.0.0.1:{self.port}"


def parse_lockfile(content: str) -> LockfileInfo | None:
    """Parse LoL lockfile text (`name:pid:port:password:protocol`)."""
    cleaned = content.strip()
    if not cleaned:
        return None
    parts = cleaned.split(":")
    if len(parts) < 5:
        return None
    try:
        return LockfileInfo(
            name=parts[0],
            pid=int(parts[1]),
            port=int(parts[2]),
            password=parts[3],
            protocol=parts[4] or "https",
        )
    except ValueError:
        return None


def map_lcu_position(position: str | None) -> str | None:
    """Normalize LCU / Live Client position strings to GoodBuilds roles."""
    if not position:
        return None
    return _LCU_ROLE_MAP.get(position.strip().lower())


def normalize_live_champion_name(
    champion_name: str | None,
    raw_champion_name: str | None = None,
) -> str | None:
    """Prefer canonical Data Dragon ID from `rawChampionName` when available."""
    if raw_champion_name:
        stripped = _RAW_CHAMP_PREFIX_RE.sub("", raw_champion_name.strip())
        if stripped:
            return stripped
    if champion_name and champion_name.strip():
        return champion_name.strip()
    return None


def parse_champ_select_session(
    session: dict[str, Any],
    champion_id_map: dict[int, str],
) -> dict[str, Any]:
    """Extract local player info, enemies, and full `draft_state` (bans & picks) from LCU session."""
    local_cell_id = session.get("localPlayerCellId")
    my_team = session.get("myTeam") or []
    their_team = session.get("theirTeam") or []
    actions = session.get("actions") or []
    bans_obj = session.get("bans") or {}

    my_cell_ids = {int(m["cellId"]) for m in my_team if m.get("cellId") is not None}
    their_cell_ids = {int(m["cellId"]) for m in their_team if m.get("cellId") is not None}

    action_picks: dict[int, int] = {}
    action_ally_bans: list[int] = []
    action_enemy_bans: list[int] = []

    for action_group in actions:
        if not isinstance(action_group, list):
            continue
        for action in action_group:
            if not isinstance(action, dict):
                continue
            atype = action.get("type")
            cid = int(action.get("championId", 0) or 0)
            actor = action.get("actorCellId")
            if cid <= 0:
                continue
            if atype == "pick" and actor is not None:
                action_picks[int(actor)] = cid
            elif atype == "ban" and action.get("completed", False):
                if actor is not None and int(actor) in my_cell_ids:
                    action_ally_bans.append(cid)
                elif actor is not None and int(actor) in their_cell_ids:
                    action_enemy_bans.append(cid)
                elif action.get("isAllyAction") is True:
                    action_ally_bans.append(cid)
                else:
                    action_enemy_bans.append(cid)

    def _id_to_champ(cid: int) -> str | None:
        if cid <= 0:
            return None
        return champion_id_map.get(cid, str(cid))

    def _resolve_champ(member: dict[str, Any]) -> str | None:
        cid = int(member.get("championId", 0) or 0)
        if cid <= 0:
            cid = int(member.get("championPickIntent", 0) or 0)
        if cid <= 0 and member.get("cellId") is not None:
            cid = action_picks.get(int(member["cellId"]), 0)
        return _id_to_champ(cid)

    # Deduplicated bans (combining session.bans + completed ban actions)
    ally_ban_ids = [int(c) for c in (bans_obj.get("myTeamBans") or []) if int(c or 0) > 0]
    enemy_ban_ids = [int(c) for c in (bans_obj.get("theirTeamBans") or []) if int(c or 0) > 0]
    for cid in action_ally_bans:
        if cid not in ally_ban_ids:
            ally_ban_ids.append(cid)
    for cid in action_enemy_bans:
        if cid not in enemy_ban_ids:
            enemy_ban_ids.append(cid)

    ally_bans = [c for cid in ally_ban_ids if (c := _id_to_champ(cid))]
    enemy_bans = [c for cid in enemy_ban_ids if (c := _id_to_champ(cid))]

    my_champion: str | None = None
    my_role: str | None = None
    ally_picks: list[dict[str, Any]] = []

    for member in my_team:
        champ = _resolve_champ(member)
        role = map_lcu_position(member.get("assignedPosition"))
        if member.get("cellId") == local_cell_id:
            my_champion = champ
            my_role = role
        if champ:
            ally_picks.append({"champion": champ, "role": role})

    enemy_entries: list[tuple[int, str, str | None]] = []
    for idx, enemy in enumerate(their_team):
        champ = _resolve_champ(enemy)
        if not champ:
            continue
        role = map_lcu_position(enemy.get("assignedPosition"))
        sort_key = _ROLE_SORT_ORDER.get(role, 10 + idx) if role else (10 + idx)
        enemy_entries.append((sort_key, champ, role))

    enemy_entries.sort(key=lambda item: item[0])
    enemies = [champ for _, champ, _ in enemy_entries]
    enemy_picks = [{"champion": champ, "role": role} for _, champ, role in enemy_entries]

    draft_state = {
        "ally_bans": ally_bans,
        "enemy_bans": enemy_bans,
        "ally_picks": ally_picks,
        "enemy_picks": enemy_picks,
        "my_champion": my_champion,
        "my_role": my_role,
    }

    return {
        "phase": "ChampSelect",
        "my_champion": my_champion,
        "my_role": my_role,
        "enemies": enemies,
        "draft_state": draft_state,
        "live_state": None,
    }


def _infer_live_role_from_player(player: dict[str, Any]) -> str | None:
    """Infer player role from Live Client `position` or summoner spells (Smite -> JUNGLE)."""
    pos = map_lcu_position(player.get("position"))
    if pos:
        return pos

    spells = player.get("summonerSpells") or {}
    spell_names = " ".join(
        str((spells.get(k) or {}).get("displayName", ""))
        + " "
        + str((spells.get(k) or {}).get("rawDisplayName", ""))
        for k in ("summonerSpellOne", "summonerSpellTwo")
    ).lower()

    if "smite" in spell_names or "castigo" in spell_names:
        return "JUNGLE"
    return None


def _extract_live_item_ids(player: dict[str, Any]) -> list[str]:
    """Extract bought item IDs from Live Client Data API player entry (excluding wards/trinkets)."""
    items: list[str] = []
    for entry in player.get("items") or []:
        if not isinstance(entry, dict):
            continue
        item_id = int(entry.get("itemID", 0) or 0)
        slot = int(entry.get("slot", 0) or 0)
        # Slot 6 is the trinket slot in LoL
        if item_id > 0 and slot != 6:
            items.append(str(item_id))
    return items


def parse_live_client_data(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract active player info, 5 enemies, and `live_state` (game_time, my_items, enemies_live)."""
    active_player = payload.get("activePlayer") or {}
    all_players = payload.get("allPlayers") or []
    game_data = payload.get("gameData") or {}
    game_time = int(float(game_data.get("gameTime", 0) or 0))

    active_ids = {
        str(active_player.get("riotId", "")).strip().lower(),
        str(active_player.get("riotIdGameName", "")).strip().lower(),
        str(active_player.get("summonerName", "")).strip().lower(),
    }
    active_ids.discard("")

    me: dict[str, Any] | None = None
    for p in all_players:
        player_ids = {
            str(p.get("riotId", "")).strip().lower(),
            str(p.get("riotIdGameName", "")).strip().lower(),
            str(p.get("summonerName", "")).strip().lower(),
        }
        player_ids.discard("")
        if active_ids & player_ids:
            me = p
            break

    if me is None and all_players:
        me = all_players[0]

    if me is None:
        return {
            "phase": "InProgress",
            "my_champion": None,
            "my_role": None,
            "enemies": [],
            "draft_state": None,
            "live_state": {
                "game_time": game_time,
                "my_items": [],
                "enemies_live": [],
            },
        }

    my_team = str(me.get("team", "ORDER")).upper()
    my_champion = normalize_live_champion_name(
        me.get("championName"),
        me.get("rawChampionName"),
    )
    my_role = _infer_live_role_from_player(me)
    my_items = _extract_live_item_ids(me)

    enemy_entries: list[tuple[int, str, dict[str, Any]]] = []
    for idx, p in enumerate(all_players):
        if str(p.get("team", "")).upper() == my_team:
            continue
        champ = normalize_live_champion_name(
            p.get("championName"),
            p.get("rawChampionName"),
        )
        if not champ:
            continue
        role = _infer_live_role_from_player(p)
        sort_key = _ROLE_SORT_ORDER.get(role, 10 + idx) if role else (10 + idx)
        scores = p.get("scores") or {}
        enemy_live = {
            "champion": champ,
            "kills": int(scores.get("kills", 0) or 0),
            "deaths": int(scores.get("deaths", 0) or 0),
            "assists": int(scores.get("assists", 0) or 0),
            "level": int(p.get("level", 1) or 1),
            "items": _extract_live_item_ids(p),
        }
        enemy_entries.append((sort_key, champ, enemy_live))

    enemy_entries.sort(key=lambda item: item[0])
    enemies = [champ for _, champ, _ in enemy_entries[:5]]
    enemies_live = [entry for _, _, entry in enemy_entries[:5]]

    return {
        "phase": "InProgress",
        "my_champion": my_champion,
        "my_role": my_role,
        "enemies": enemies,
        "draft_state": None,
        "live_state": {
            "game_time": game_time,
            "my_items": my_items,
            "enemies_live": enemies_live,
        },
    }


def parse_ranked_stats(payload: dict[str, Any]) -> dict[str, Any]:
    """Parse `/lol-ranked/v1/ranked-stats/{puuid}` SoloQ entry."""
    queue_map = payload.get("queueMap") or {}
    solo = queue_map.get("RANKED_SOLO_5x5") or {}
    tier = str(solo.get("tier") or "UNRANKED").upper()
    if tier in ("", "NONE", "NA"):
        tier = "UNRANKED"
    division = str(solo.get("division") or "")
    if division in ("NA", "NONE") or tier in ("UNRANKED", "MASTER", "GRANDMASTER", "CHALLENGER"):
        division = ""
    return {
        "tier": tier,
        "division": division,
        "lp": int(solo.get("leaguePoints", 0) or 0),
        "wins": int(solo.get("wins", 0) or 0),
        "losses": int(solo.get("losses", 0) or 0),
    }


def parse_masteries(
    entries: list[dict[str, Any]],
    champion_id_map: dict[int, str],
    *,
    now_ts: float | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Parse top champion masteries with human-readable last played date and days ago."""
    now = now_ts if now_ts is not None else time.time()
    sorted_entries = sorted(
        entries,
        key=lambda e: int(e.get("championPoints", 0) or 0),
        reverse=True,
    )

    result: list[dict[str, Any]] = []
    for entry in sorted_entries[:limit]:
        cid = int(entry.get("championId", 0) or 0)
        if cid <= 0:
            continue
        champ_name = champion_id_map.get(cid, str(cid))
        last_play_ms = int(entry.get("lastPlayTime", 0) or 0)
        last_date: str | None = None
        days_ago: int | None = None
        if last_play_ms > 0:
            last_sec = last_play_ms / 1000.0
            dt = datetime.fromtimestamp(last_sec, tz=timezone.utc)
            last_date = dt.strftime("%Y-%m-%d")
            days_ago = max(0, int((now - last_sec) // 86400))

        result.append(
            {
                "champion": champ_name,
                "points": int(entry.get("championPoints", 0) or 0),
                "level": int(entry.get("championLevel", 0) or 0),
                "last_played_days_ago": days_ago,
                "last_played_date": last_date,
            }
        )
    return result


def parse_match_history(
    payload: dict[str, Any],
    champion_id_map: dict[int, str],
    puuid: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Aggregate recently played champions (~20 games) with game count and winrate."""
    games_container = payload.get("games")
    if isinstance(games_container, dict):
        games = games_container.get("games") or []
    elif isinstance(games_container, list):
        games = games_container
    else:
        games = []

    counts: dict[str, int] = defaultdict(int)
    wins: dict[str, int] = defaultdict(int)

    for game in games:
        if not isinstance(game, dict):
            continue
        participants = game.get("participants") or []
        identities = game.get("participantIdentities") or []

        target_pid: int | None = None
        if puuid and identities:
            for ident in identities:
                player_obj = ident.get("player") or {}
                if str(player_obj.get("puuid", "")).strip() == puuid:
                    target_pid = int(ident.get("participantId", 0) or 0)
                    break

        participant: dict[str, Any] | None = None
        if target_pid is not None:
            participant = next(
                (p for p in participants if int(p.get("participantId", 0) or 0) == target_pid),
                None,
            )
        if participant is None and participants:
            # LCU match history endpoint often returns only the queried player in `participants`
            participant = participants[0]

        if participant is None:
            continue

        cid = int(participant.get("championId", 0) or 0)
        if cid <= 0:
            continue
        champ = champion_id_map.get(cid, str(cid))
        stats = participant.get("stats") or {}
        won = bool(stats.get("win", participant.get("win", False)))

        counts[champ] += 1
        if won:
            wins[champ] += 1

    aggregated = []
    for champ, games_played in counts.items():
        w = wins[champ]
        wr = round((w / games_played) * 100.0, 1) if games_played > 0 else 0.0
        aggregated.append(
            {
                "champion": champ,
                "games": games_played,
                "wins": w,
                "winrate": wr,
            }
        )

    aggregated.sort(key=lambda item: (-item["games"], -item["winrate"], item["champion"]))
    return aggregated[:limit]


def find_lockfile() -> LockfileInfo | None:
    """Locate and read the active League of Legends lockfile on Windows."""
    candidates: list[Path] = []
    env_path = os.environ.get("LOL_LOCKFILE_PATH")
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend(DEFAULT_LOCKFILE_PATHS)

    for path in candidates:
        if path.is_file():
            try:
                parsed = parse_lockfile(path.read_text(encoding="utf-8", errors="ignore"))
                if parsed is not None:
                    return parsed
            except OSError:
                continue

    if os.name == "nt":
        try:
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_Process -Filter \"name='LeagueClientUx.exe'\").CommandLine",
                ],
                capture_output=True,
                text=True,
                timeout=2.5,
                check=False,
            )
            match = _INSTALL_DIR_RE.search(proc.stdout or "")
            if match:
                install_dir = match.group(1) or match.group(2)
                lf = Path(install_dir) / "lockfile"
                if lf.is_file():
                    return parse_lockfile(lf.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            pass

    return None


class CompanionState:
    """In-memory bridge state polled every 2 seconds + 15-minute Clash scout cache."""

    def __init__(self) -> None:
        self.champion_id_map: dict[int, str] = {}
        self._scout_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self.status: dict[str, Any] = {
            "connected": True,
            "client_detected": False,
            "phase": "None",
            "my_champion": None,
            "my_role": None,
            "enemies": [],
            "draft_state": None,
            "live_state": None,
            "version": COMPANION_VERSION,
        }

    async def load_champion_id_map(self) -> None:
        """Load numeric championId -> canonical Data Dragon ID mapping once at startup."""
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                versions_res = await client.get(f"{DDRAGON_BASE}/api/versions.json")
                versions_res.raise_for_status()
                latest = versions_res.json()[0]
                champs_res = await client.get(
                    f"{DDRAGON_BASE}/cdn/{latest}/data/en_US/champion.json"
                )
                champs_res.raise_for_status()
                data = champs_res.json().get("data", {})
                mapping: dict[int, str] = {}
                for champ_id, entry in data.items():
                    key = entry.get("key")
                    if key is not None:
                        mapping[int(key)] = str(entry.get("id", champ_id))
                self.champion_id_map = mapping
                logger.info(
                    "Data Dragon champion map synced (%d champions, patch %s).",
                    len(mapping),
                    latest,
                )
        except Exception as exc:
            logger.warning("Could not load Data Dragon champion map (will retry): %s", exc)

    async def poll_once(self) -> dict[str, Any]:
        """Check Live Client Data API (2999) first, then LCU lockfile for ChampSelect."""
        # 1. Active in-game detection via Live Client Data API (port 2999)
        try:
            async with httpx.AsyncClient(verify=False, timeout=1.2) as client:
                res = await client.get(LIVE_CLIENT_URL)
                if res.status_code == 200:
                    parsed = parse_live_client_data(res.json())
                    self.status = {
                        "connected": True,
                        "client_detected": True,
                        **parsed,
                        "version": COMPANION_VERSION,
                    }
                    return self.status
        except Exception:
            pass

        # 2. League Client LCU API via lockfile (Champ Select / Lobby / Idle)
        lockfile = find_lockfile()
        if lockfile is None:
            self.status = {
                "connected": True,
                "client_detected": False,
                "phase": "None",
                "my_champion": None,
                "my_role": None,
                "enemies": [],
                "draft_state": None,
                "live_state": None,
                "version": COMPANION_VERSION,
            }
            return self.status

        if not self.champion_id_map:
            await self.load_champion_id_map()

        try:
            auth = httpx.BasicAuth("riot", lockfile.password)
            async with httpx.AsyncClient(verify=False, auth=auth, timeout=1.5) as client:
                phase_res = await client.get(
                    f"{lockfile.base_url}/lol-gameflow/v1/gameflow-phase"
                )
                raw_phase = str(phase_res.json()) if phase_res.status_code == 200 else "None"

                if raw_phase == "ChampSelect":
                    cs_res = await client.get(
                        f"{lockfile.base_url}/lol-champ-select/v1/session"
                    )
                    if cs_res.status_code == 200:
                        parsed_cs = parse_champ_select_session(
                            cs_res.json(),
                            self.champion_id_map,
                        )
                        self.status = {
                            "connected": True,
                            "client_detected": True,
                            **parsed_cs,
                            "version": COMPANION_VERSION,
                        }
                        return self.status

                normalized_phase: GamePhase = (
                    "InProgress"
                    if raw_phase in ("InProgress", "Reconnect")
                    else "ChampSelect"
                    if raw_phase == "ChampSelect"
                    else "None"
                )
                self.status = {
                    "connected": True,
                    "client_detected": True,
                    "phase": normalized_phase,
                    "my_champion": None,
                    "my_role": None,
                    "enemies": [],
                    "draft_state": None,
                    "live_state": None,
                    "version": COMPANION_VERSION,
                }
                return self.status
        except Exception:
            self.status = {
                "connected": True,
                "client_detected": False,
                "phase": "None",
                "my_champion": None,
                "my_role": None,
                "enemies": [],
                "draft_state": None,
                "live_state": None,
                "version": COMPANION_VERSION,
            }
            return self.status

    async def _resolve_puuid_lcu(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        riot_id: str,
    ) -> str | None:
        """Resolve Riot ID (`Nombre#TAG`) to PUUID using LCU summoner/alias endpoints."""
        cleaned = riot_id.strip()
        if "#" in cleaned:
            game_name, tag_line = [part.strip() for part in cleaned.split("#", 1)]
            # Modern LCU alias lookup
            try:
                alias_res = await client.get(
                    f"{base_url}/lol-summoner/v1/alias/lookup",
                    params={"gameName": game_name, "tagLine": tag_line},
                )
                if alias_res.status_code == 200:
                    puuid = alias_res.json().get("puuid")
                    if puuid:
                        return str(puuid)
            except Exception:
                pass

        # Fallback: standard LCU summoner lookup by name (supports Name#TAG on modern LCU)
        try:
            res = await client.get(
                f"{base_url}/lol-summoner/v1/summoners",
                params={"name": cleaned},
            )
            if res.status_code == 200:
                puuid = res.json().get("puuid")
                if puuid:
                    return str(puuid)
        except Exception:
            pass

        return None

    async def scout_player(
        self,
        riot_id: str,
        *,
        client: httpx.AsyncClient,
        base_url: str,
    ) -> dict[str, Any]:
        """Scout a single player via LCU with 15-minute in-memory cache."""
        cache_key = riot_id.strip().lower()
        cached = self._scout_cache.get(cache_key)
        if cached is not None:
            expires_at, data = cached
            if time.monotonic() < expires_at:
                return data
            self._scout_cache.pop(cache_key, None)

        puuid = await self._resolve_puuid_lcu(client, base_url, riot_id)
        if not puuid:
            return {
                "riot_id": riot_id,
                "puuid": None,
                "rank": {"tier": "UNRANKED", "division": "", "lp": 0, "wins": 0, "losses": 0},
                "masteries": [],
                "recent_champs": [],
                "error": f"No se encontró a '{riot_id}' en el cliente de LoL.",
            }

        encoded_puuid = quote(puuid, safe="")

        # Fetch ranked stats, top masteries, and last ~20 matches concurrently
        ranked_task = client.get(f"{base_url}/lol-ranked/v1/ranked-stats/{encoded_puuid}")
        mastery_task = client.get(
            f"{base_url}/lol-champion-mastery/v1/{encoded_puuid}/champion-mastery"
        )
        history_task = client.get(
            f"{base_url}/lol-match-history/v1/products/lol/{encoded_puuid}/matches",
            params={"begIndex": 0, "endIndex": 20},
        )

        ranked_res, mastery_res, history_res = await asyncio.gather(
            ranked_task, mastery_task, history_task, return_exceptions=True
        )

        rank = {"tier": "UNRANKED", "division": "", "lp": 0, "wins": 0, "losses": 0}
        if isinstance(ranked_res, httpx.Response) and ranked_res.status_code == 200:
            rank = parse_ranked_stats(ranked_res.json())

        masteries: list[dict[str, Any]] = []
        if isinstance(mastery_res, httpx.Response) and mastery_res.status_code == 200:
            raw_masteries = mastery_res.json()
            if isinstance(raw_masteries, list):
                masteries = parse_masteries(raw_masteries, self.champion_id_map, limit=5)

        recent_champs: list[dict[str, Any]] = []
        if isinstance(history_res, httpx.Response) and history_res.status_code == 200:
            recent_champs = parse_match_history(
                history_res.json(),
                self.champion_id_map,
                puuid=puuid,
                limit=5,
            )

        profile = {
            "riot_id": riot_id,
            "puuid": puuid,
            "rank": rank,
            "masteries": masteries,
            "recent_champs": recent_champs,
            "error": None,
        }
        self._scout_cache[cache_key] = (
            time.monotonic() + SCOUT_CACHE_TTL_SECONDS,
            profile,
        )
        return profile

    async def scout_players(
        self,
        players: list[str],
        *,
        external_client: httpx.AsyncClient | None = None,
        lockfile_override: LockfileInfo | None = None,
    ) -> dict[str, Any]:
        """Scout multiple Riot IDs without letting a single failure break the batch."""
        cleaned_players = [p.strip() for p in players if p and p.strip()]
        if not cleaned_players:
            return {"client_detected": True, "players": []}

        lockfile = lockfile_override or find_lockfile()
        if lockfile is None:
            return {
                "client_detected": False,
                "players": [
                    {
                        "riot_id": riot_id,
                        "puuid": None,
                        "rank": {"tier": "UNRANKED", "division": "", "lp": 0, "wins": 0, "losses": 0},
                        "masteries": [],
                        "recent_champs": [],
                        "error": "Cliente de League of Legends cerrado. Ábrelo para escanear perfiles.",
                    }
                    for riot_id in cleaned_players
                ],
            }

        if not self.champion_id_map:
            await self.load_champion_id_map()

        async def _run(client: httpx.AsyncClient) -> list[dict[str, Any]]:
            results: list[dict[str, Any]] = []
            for riot_id in cleaned_players:
                try:
                    profile = await self.scout_player(
                        riot_id,
                        client=client,
                        base_url=lockfile.base_url,
                    )
                    results.append(profile)
                except Exception as exc:
                    results.append(
                        {
                            "riot_id": riot_id,
                            "puuid": None,
                            "rank": {"tier": "UNRANKED", "division": "", "lp": 0, "wins": 0, "losses": 0},
                            "masteries": [],
                            "recent_champs": [],
                            "error": f"Error al escanear a '{riot_id}': {exc}",
                        }
                    )
            return results

        if external_client is not None:
            profiles = await _run(external_client)
        else:
            auth = httpx.BasicAuth("riot", lockfile.password)
            async with httpx.AsyncClient(verify=False, auth=auth, timeout=6.0) as client:
                profiles = await _run(client)

        return {"client_detected": True, "players": profiles}


state = CompanionState()


async def _poll_loop() -> None:
    await state.load_champion_id_map()
    last_phase: str | None = None
    while True:
        current = await state.poll_once()
        if current["phase"] != last_phase:
            last_phase = current["phase"]
            logger.info(
                "Estado LoL: phase=%s | champ=%s (%s) | enemies=%s",
                current["phase"],
                current["my_champion"],
                current["my_role"],
                current["enemies"],
            )
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


def create_companion_app(
    enable_poller: bool = True,
    companion_state: CompanionState | None = None,
) -> FastAPI:
    active_state = companion_state or state

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        task: asyncio.Task[None] | None = None
        if enable_poller:
            task = asyncio.create_task(_poll_loop())
        yield
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    app = FastAPI(
        title="GoodBuilds Companion Bridge",
        version=COMPANION_VERSION,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_private_network_header(request: Request, call_next):
        """Allow HTTPS web origins (e.g. Vercel) to reach 127.0.0.1 in Chromium browsers."""
        origin = request.headers.get("origin")
        is_pna_preflight = (
            request.method == "OPTIONS"
            and request.headers.get("access-control-request-private-network") == "true"
            and origin in ALLOWED_ORIGINS
        )
        if is_pna_preflight:
            return Response(
                status_code=200,
                headers={
                    "Access-Control-Allow-Origin": origin or "",
                    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                    "Access-Control-Allow-Headers": request.headers.get(
                        "access-control-request-headers", "*"
                    ),
                    "Access-Control-Allow-Private-Network": "true",
                    "Vary": "Origin",
                },
            )

        response = await call_next(request)
        if origin in ALLOWED_ORIGINS:
            response.headers["Access-Control-Allow-Private-Network"] = "true"
        return response

    @app.get("/status")
    async def get_status() -> dict[str, Any]:
        return active_state.status

    @app.post("/scout")
    async def scout_players(payload: ScoutRequest) -> dict[str, Any]:
        return await active_state.scout_players(payload.players)

    return app


app = create_companion_app()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [GoodBuilds Companion] %(message)s",
        datefmt="%H:%M:%S",
    )
    print("============================================================")
    print(f"  GoodBuilds Companion v{COMPANION_VERSION}")
    print(f"  Puente local activo en: http://{COMPANION_HOST}:{COMPANION_PORT}/status")
    print(f"  Clash Scout LCU en:     http://{COMPANION_HOST}:{COMPANION_PORT}/scout")
    print("  Mantén esta ventana abierta mientras juegas League of Legends.")
    print("============================================================")
    uvicorn.run(
        app,
        host=COMPANION_HOST,
        port=COMPANION_PORT,
        log_level="warning",
    )


if __name__ == "__main__":
    main()
