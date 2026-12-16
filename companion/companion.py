"""GoodBuilds Companion (v1.1) — Local League of Legends LCU & Live Client bridge.

Detects active Champ Select (via League Client LCU lockfile) and active games
(via Riot's local Live Client Data API at https://127.0.0.1:2999) and exposes a
lightweight HTTP bridge at http://127.0.0.1:4747/status for the GoodBuilds web app.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
import logging
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import httpx
import uvicorn

COMPANION_VERSION = "1.1.0"
COMPANION_HOST = "127.0.0.1"
COMPANION_PORT = 4747
POLL_INTERVAL_SECONDS = 2.0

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
    """Extract local player champion, role, and picked enemy champions from LCU session JSON."""
    local_cell_id = session.get("localPlayerCellId")
    my_team = session.get("myTeam") or []
    their_team = session.get("theirTeam") or []
    actions = session.get("actions") or []

    # Build a fallback map cellId -> championId from pick actions (covers live hover/lock)
    action_picks: dict[int, int] = {}
    for action_group in actions:
        if not isinstance(action_group, list):
            continue
        for action in action_group:
            if not isinstance(action, dict):
                continue
            if action.get("type") == "pick":
                cid = int(action.get("championId", 0) or 0)
                actor = action.get("actorCellId")
                if cid > 0 and actor is not None:
                    action_picks[int(actor)] = cid

    def _resolve_champ(member: dict[str, Any]) -> str | None:
        cid = int(member.get("championId", 0) or 0)
        if cid <= 0:
            cid = int(member.get("championPickIntent", 0) or 0)
        if cid <= 0 and member.get("cellId") is not None:
            cid = action_picks.get(int(member["cellId"]), 0)
        if cid <= 0:
            return None
        return champion_id_map.get(cid, str(cid))

    my_champion: str | None = None
    my_role: str | None = None

    for member in my_team:
        if member.get("cellId") == local_cell_id:
            my_champion = _resolve_champ(member)
            my_role = map_lcu_position(member.get("assignedPosition"))
            break

    # Order enemies by assignedPosition when available so lane opponent alignment stays accurate
    enemy_entries: list[tuple[int, str]] = []
    for idx, enemy in enumerate(their_team):
        champ = _resolve_champ(enemy)
        if not champ:
            continue
        role = map_lcu_position(enemy.get("assignedPosition"))
        sort_key = _ROLE_SORT_ORDER.get(role, 10 + idx) if role else (10 + idx)
        enemy_entries.append((sort_key, champ))

    enemy_entries.sort(key=lambda item: item[0])
    enemies = [champ for _, champ in enemy_entries]

    return {
        "phase": "ChampSelect",
        "my_champion": my_champion,
        "my_role": my_role,
        "enemies": enemies,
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


def parse_live_client_data(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract active player champion, role, and 5 enemy champions from Live Client Data API."""
    active_player = payload.get("activePlayer") or {}
    all_players = payload.get("allPlayers") or []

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
        }

    my_team = str(me.get("team", "ORDER")).upper()
    my_champion = normalize_live_champion_name(
        me.get("championName"),
        me.get("rawChampionName"),
    )
    my_role = _infer_live_role_from_player(me)

    enemy_entries: list[tuple[int, str]] = []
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
        enemy_entries.append((sort_key, champ))

    enemy_entries.sort(key=lambda item: item[0])
    enemies = [champ for _, champ in enemy_entries[:5]]

    return {
        "phase": "InProgress",
        "my_champion": my_champion,
        "my_role": my_role,
        "enemies": enemies,
    }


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

    # Fallback on Windows: inspect LeagueClientUx.exe command line for custom install directory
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
    """Thread/async-safe in-memory state polled every 2 seconds."""

    def __init__(self) -> None:
        self.champion_id_map: dict[int, str] = {}
        self.status: dict[str, Any] = {
            "connected": True,
            "client_detected": False,
            "phase": "None",
            "my_champion": None,
            "my_role": None,
            "enemies": [],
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
                "version": COMPANION_VERSION,
            }
            return self.status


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


def create_companion_app(enable_poller: bool = True) -> FastAPI:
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
        allow_methods=["GET", "OPTIONS"],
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
            from fastapi.responses import Response

            return Response(
                status_code=200,
                headers={
                    "Access-Control-Allow-Origin": origin or "",
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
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
        return state.status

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
