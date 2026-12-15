"""Challenger/GM Match ETL pipeline and `--seed-demo` synthetic dataset generator.

Usage:
    python -m app.scripts.ingest_pro_matches --platform kr --players 10 --matches 5
    python -m app.scripts.ingest_pro_matches --seed-demo
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import AsyncSessionLocal, init_db
from app.engine.recommender import (
    SituationalRecommender,
    analyze_enemy_comp,
    enemy_analysis_to_profile_dict,
)
from app.models.pro_match import ProMatchSnapshot
from app.schemas.models import ChampionProfile, Role, TaggedItem
from app.services.cache import CacheService
from app.services.ddragon import DataDragonService
from app.services.riot_client import RiotAPIClient, RiotAPIError, normalize_platform

logger = logging.getLogger(__name__)

RIOT_POSITION_TO_ROLE: dict[str, Role] = {
    "TOP": "TOP",
    "JUNGLE": "JUNGLE",
    "MIDDLE": "MID",
    "BOTTOM": "ADC",
    "UTILITY": "SUPPORT",
}

# Synthetic demo seed blueprint: 41 realistic Challenger snapshots across 8 iconic champions.
# Each entry specifies champion, role, match_tag, win flag, enemy_profile, and preferred items.
# Preferred items are validated against the current Data Dragon patch (with automatic fallback
# to patch-valid items from the situational recommender if an ID is absent in a given patch/mock).
_DEMO_SCENARIOS: list[dict[str, Any]] = [
    # --- Jinx (ADC) - 9 matches covering all 3 presets (3 each -> activates challenger_data!) ---
    {
        "match_id": "DEMO_JINX_AD_1",
        "champion": "Jinx",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 1.0, "ap_ratio": 0.0, "tanks": 2, "healers": 0, "cc_score": 3, "shields": 3},
        "preferred_items": ["3031", "6672", "3047", "3036", "3026", "3046"],
    },
    {
        "match_id": "DEMO_JINX_AD_2",
        "champion": "Jinx",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.9, "ap_ratio": 0.1, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 2},
        "preferred_items": ["3031", "6672", "3047", "3036", "3026", "3046"],
    },
    {
        "match_id": "DEMO_JINX_AD_3",
        "champion": "Jinx",
        "role": "ADC",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.85, "ap_ratio": 0.15, "tanks": 3, "healers": 0, "cc_score": 3, "shields": 2},
        "preferred_items": ["3031", "3153", "3047", "3036", "3026", "3046"],
    },
    {
        "match_id": "DEMO_JINX_HEAL_1",
        "champion": "Jinx",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 0, "healers": 4, "cc_score": 2, "shields": 0},
        "preferred_items": ["3031", "6672", "3006", "3033", "3046", "6676"],
    },
    {
        "match_id": "DEMO_JINX_HEAL_2",
        "champion": "Jinx",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.6, "ap_ratio": 0.4, "tanks": 1, "healers": 3, "cc_score": 2, "shields": 1},
        "preferred_items": ["3031", "6672", "3006", "3033", "3046", "3153"],
    },
    {
        "match_id": "DEMO_JINX_HEAL_3",
        "champion": "Jinx",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.4, "ap_ratio": 0.6, "tanks": 0, "healers": 3, "cc_score": 2, "shields": 1},
        "preferred_items": ["3031", "6672", "3006", "3033", "3046", "3156"],
    },
    {
        "match_id": "DEMO_JINX_APCC_1",
        "champion": "Jinx",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 2, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["3031", "6672", "3111", "3139", "3156", "3036"],
    },
    {
        "match_id": "DEMO_JINX_APCC_2",
        "champion": "Jinx",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 1, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["3031", "6672", "3111", "3139", "3156", "3046"],
    },
    {
        "match_id": "DEMO_JINX_APCC_3",
        "champion": "Jinx",
        "role": "ADC",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.1, "ap_ratio": 0.9, "tanks": 2, "healers": 0, "cc_score": 5, "shields": 3},
        "preferred_items": ["3031", "6672", "3111", "3139", "3091", "3036"],
    },
    # --- Ahri (MID) - 5 matches ---
    {
        "match_id": "DEMO_AHRI_HEAL_1",
        "champion": "Ahri",
        "role": "MID",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 0, "healers": 4, "cc_score": 2, "shields": 0},
        "preferred_items": ["6655", "4645", "3020", "3165", "3089", "3157"],
    },
    {
        "match_id": "DEMO_AHRI_HEAL_2",
        "champion": "Ahri",
        "role": "MID",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.6, "ap_ratio": 0.4, "tanks": 1, "healers": 3, "cc_score": 2, "shields": 1},
        "preferred_items": ["6655", "4645", "3020", "3165", "3089", "6653"],
    },
    {
        "match_id": "DEMO_AHRI_HEAL_3",
        "champion": "Ahri",
        "role": "MID",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.4, "ap_ratio": 0.6, "tanks": 0, "healers": 3, "cc_score": 3, "shields": 1},
        "preferred_items": ["6655", "3165", "3111", "3102", "3089", "3135"],
    },
    {
        "match_id": "DEMO_AHRI_AD_1",
        "champion": "Ahri",
        "role": "MID",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.8, "ap_ratio": 0.2, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 2},
        "preferred_items": ["6655", "3157", "3020", "6653", "3135", "3089"],
    },
    {
        "match_id": "DEMO_AHRI_AP_1",
        "champion": "Ahri",
        "role": "MID",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 1, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["6655", "3102", "3111", "4645", "3089", "3135"],
    },
    # --- Lee Sin (JUNGLE) - 5 matches ---
    {
        "match_id": "DEMO_LEESIN_AD_1",
        "champion": "LeeSin",
        "role": "JUNGLE",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.8, "ap_ratio": 0.2, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 2},
        "preferred_items": ["6692", "3071", "3047", "6333", "3026", "6610"],
    },
    {
        "match_id": "DEMO_LEESIN_AD_2",
        "champion": "LeeSin",
        "role": "JUNGLE",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.9, "ap_ratio": 0.1, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 1},
        "preferred_items": ["6692", "3071", "3047", "6333", "3026", "3053"],
    },
    {
        "match_id": "DEMO_LEESIN_AD_3",
        "champion": "LeeSin",
        "role": "JUNGLE",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.75, "ap_ratio": 0.25, "tanks": 1, "healers": 1, "cc_score": 2, "shields": 2},
        "preferred_items": ["6692", "3071", "3047", "6333", "3053", "3026"],
    },
    {
        "match_id": "DEMO_LEESIN_AP_1",
        "champion": "LeeSin",
        "role": "JUNGLE",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 1, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["6692", "3156", "3111", "3071", "3026", "6610"],
    },
    {
        "match_id": "DEMO_LEESIN_HEAL_1",
        "champion": "LeeSin",
        "role": "JUNGLE",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 1, "healers": 3, "cc_score": 2, "shields": 1},
        "preferred_items": ["6692", "6609", "3111", "3071", "6333", "3026"],
    },
    # --- Darius (TOP) - 5 matches ---
    {
        "match_id": "DEMO_DARIUS_AD_1",
        "champion": "Darius",
        "role": "TOP",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.85, "ap_ratio": 0.15, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 2},
        "preferred_items": ["3078", "3071", "3047", "6333", "3053", "3742"],
    },
    {
        "match_id": "DEMO_DARIUS_AD_2",
        "champion": "Darius",
        "role": "TOP",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.9, "ap_ratio": 0.1, "tanks": 2, "healers": 0, "cc_score": 3, "shields": 2},
        "preferred_items": ["3078", "3071", "3047", "6333", "3143", "3053"],
    },
    {
        "match_id": "DEMO_DARIUS_AD_3",
        "champion": "Darius",
        "role": "TOP",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.8, "ap_ratio": 0.2, "tanks": 1, "healers": 0, "cc_score": 2, "shields": 1},
        "preferred_items": ["3078", "3071", "3047", "6333", "3075", "3053"],
    },
    {
        "match_id": "DEMO_DARIUS_HEAL_1",
        "champion": "Darius",
        "role": "TOP",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 1, "healers": 3, "cc_score": 2, "shields": 0},
        "preferred_items": ["3078", "3075", "3111", "3071", "3053", "2504"],
    },
    {
        "match_id": "DEMO_DARIUS_AP_1",
        "champion": "Darius",
        "role": "TOP",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 2, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["3078", "2504", "3111", "3053", "3071", "3156"],
    },
    # --- Thresh (SUPPORT) - 5 matches ---
    {
        "match_id": "DEMO_THRESH_AD_1",
        "champion": "Thresh",
        "role": "SUPPORT",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.8, "ap_ratio": 0.2, "tanks": 1, "healers": 0, "cc_score": 2, "shields": 1},
        "preferred_items": ["3190", "3109", "3047", "3110", "3075", "3050"],
    },
    {
        "match_id": "DEMO_THRESH_AD_2",
        "champion": "Thresh",
        "role": "SUPPORT",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.9, "ap_ratio": 0.1, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 2},
        "preferred_items": ["3190", "3109", "3047", "3110", "3075", "3143"],
    },
    {
        "match_id": "DEMO_THRESH_AD_3",
        "champion": "Thresh",
        "role": "SUPPORT",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.85, "ap_ratio": 0.15, "tanks": 2, "healers": 1, "cc_score": 3, "shields": 2},
        "preferred_items": ["3190", "3109", "3047", "3075", "3110", "3050"],
    },
    {
        "match_id": "DEMO_THRESH_AP_1",
        "champion": "Thresh",
        "role": "SUPPORT",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 1, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["3190", "2504", "3111", "3222", "3109", "3050"],
    },
    {
        "match_id": "DEMO_THRESH_HEAL_1",
        "champion": "Thresh",
        "role": "SUPPORT",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 1, "healers": 3, "cc_score": 2, "shields": 1},
        "preferred_items": ["3190", "3075", "3111", "3109", "3050", "2504"],
    },
    # --- Zeri (ADC) - 4 matches ---
    {
        "match_id": "DEMO_ZERI_TANK_1",
        "champion": "Zeri",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.7, "ap_ratio": 0.3, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 2},
        "preferred_items": ["3031", "3087", "3006", "3036", "3046", "3026"],
    },
    {
        "match_id": "DEMO_ZERI_TANK_2",
        "champion": "Zeri",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.8, "ap_ratio": 0.2, "tanks": 3, "healers": 0, "cc_score": 3, "shields": 2},
        "preferred_items": ["3031", "6672", "3047", "3036", "3153", "3026"],
    },
    {
        "match_id": "DEMO_ZERI_TANK_3",
        "champion": "Zeri",
        "role": "ADC",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.65, "ap_ratio": 0.35, "tanks": 2, "healers": 1, "cc_score": 2, "shields": 1},
        "preferred_items": ["3031", "6672", "3006", "3036", "3046", "3156"],
    },
    {
        "match_id": "DEMO_ZERI_AP_1",
        "champion": "Zeri",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 1, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["3031", "6672", "3111", "3139", "3156", "3046"],
    },
    # --- Yasuo (MID) - 4 matches ---
    {
        "match_id": "DEMO_YASUO_APCC_1",
        "champion": "Yasuo",
        "role": "MID",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.2, "ap_ratio": 0.8, "tanks": 1, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["3153", "3031", "3111", "3139", "3091", "3026"],
    },
    {
        "match_id": "DEMO_YASUO_APCC_2",
        "champion": "Yasuo",
        "role": "MID",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.25, "ap_ratio": 0.75, "tanks": 1, "healers": 0, "cc_score": 3, "shields": 1},
        "preferred_items": ["3153", "3031", "3111", "3139", "3156", "6333"],
    },
    {
        "match_id": "DEMO_YASUO_APCC_3",
        "champion": "Yasuo",
        "role": "MID",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.15, "ap_ratio": 0.85, "tanks": 2, "healers": 0, "cc_score": 4, "shields": 2},
        "preferred_items": ["3153", "3031", "3111", "3139", "3036", "3156"],
    },
    {
        "match_id": "DEMO_YASUO_HEAL_1",
        "champion": "Yasuo",
        "role": "MID",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 1, "healers": 3, "cc_score": 2, "shields": 1},
        "preferred_items": ["3153", "3031", "3006", "3033", "6333", "3026"],
    },
    # --- Kai'Sa (ADC) - 4 matches ---
    {
        "match_id": "DEMO_KAISA_TANK_1",
        "champion": "Kaisa",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 2, "healers": 0, "cc_score": 3, "shields": 2},
        "preferred_items": ["6672", "3153", "3006", "3036", "3046", "3157"],
    },
    {
        "match_id": "DEMO_KAISA_TANK_2",
        "champion": "Kaisa",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.6, "ap_ratio": 0.4, "tanks": 2, "healers": 0, "cc_score": 2, "shields": 2},
        "preferred_items": ["6672", "3153", "3006", "3036", "3046", "3026"],
    },
    {
        "match_id": "DEMO_KAISA_TANK_3",
        "champion": "Kaisa",
        "role": "ADC",
        "win": True,
        "enemy_profile": {"ad_ratio": 0.45, "ap_ratio": 0.55, "tanks": 3, "healers": 0, "cc_score": 3, "shields": 1},
        "preferred_items": ["6672", "3153", "3111", "3036", "3156", "3046"],
    },
    {
        "match_id": "DEMO_KAISA_HEAL_1",
        "champion": "Kaisa",
        "role": "ADC",
        "win": False,
        "enemy_profile": {"ad_ratio": 0.5, "ap_ratio": 0.5, "tanks": 0, "healers": 3, "cc_score": 2, "shields": 1},
        "preferred_items": ["6672", "3031", "3006", "3033", "3046", "3156"],
    },
]


def map_team_position_to_role(team_position: str | None) -> Role | None:
    """Convert Riot Match-V5 `teamPosition` to GoodBuilds Role."""
    if not team_position:
        return None
    return RIOT_POSITION_TO_ROLE.get(team_position.strip().upper())


async def upsert_pro_match_snapshot(
    session: AsyncSession,
    *,
    match_id: str,
    patch: str,
    champion_id: str,
    role: Role,
    enemy_profile_json: dict[str, Any],
    items_json: list[str],
    win: bool,
) -> bool:
    """Insert or update a ProMatchSnapshot uniquely keyed by (match_id, champion_id).

    Returns True if a new row was inserted, False if an existing row was updated.
    """
    stmt = select(ProMatchSnapshot).where(
        ProMatchSnapshot.match_id == match_id,
        ProMatchSnapshot.champion_id == champion_id,
    )
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        existing.patch = patch
        existing.role = role
        existing.enemy_profile_json = enemy_profile_json
        existing.items_json = items_json
        existing.win = win
        return False

    session.add(
        ProMatchSnapshot(
            match_id=match_id,
            patch=patch,
            champion_id=champion_id,
            role=role,
            enemy_profile_json=enemy_profile_json,
            items_json=items_json,
            win=win,
        )
    )
    return True


def _extract_major_minor(version_str: str) -> str:
    parts = version_str.split(".")
    return ".".join(parts[:2]) if len(parts) >= 2 else version_str


async def ingest_challenger_matches(
    session: AsyncSession,
    riot_client: RiotAPIClient,
    ddragon: DataDragonService,
    *,
    platform: str = "kr",
    players: int = 10,
    matches_per_player: int = 5,
    queue: int = 420,
    current_patch_only: bool = True,
) -> dict[str, int]:
    """Download Challenger SoloQ matches from Riot API and upsert ProMatchSnapshots."""
    plat = normalize_platform(platform)
    patch = await ddragon.get_latest_version()
    patch_prefix = _extract_major_minor(patch)

    tagged_items = await ddragon.get_tagged_items(patch=patch)
    valid_item_ids = {item.item_id for item in tagged_items}

    logger.info("Fetching top %d Challenger entries from %s (patch %s)...", players, plat, patch)
    entries = await riot_client.get_challenger_entries(plat)
    top_entries = entries[: max(1, players)]

    puuids: list[str] = []
    for entry in top_entries:
        puuid = entry.get("puuid")
        if not puuid and entry.get("summonerId"):
            try:
                summ = await riot_client.get_summoner_by_id(str(entry["summonerId"]), plat)
                puuid = summ.get("puuid")
            except RiotAPIError as exc:
                logger.warning("Could not resolve summonerId %s: %s", entry.get("summonerId"), exc)
                continue
        if puuid:
            puuids.append(str(puuid))

    seen_match_ids: set[str] = set()
    match_ids: list[str] = []
    for puuid in puuids:
        try:
            ids = await riot_client.get_match_ids(puuid, plat, count=matches_per_player, queue=queue)
        except RiotAPIError as exc:
            logger.warning("Failed fetching match IDs for puuid %s: %s", puuid[:10], exc)
            continue
        for mid in ids:
            if mid not in seen_match_ids:
                seen_match_ids.add(mid)
                match_ids.append(mid)

    stats = {"matches_processed": 0, "inserted": 0, "updated": 0, "skipped": 0}
    champ_cache: dict[str, ChampionProfile] = {}

    async def _get_profile(champ_name: str) -> ChampionProfile | None:
        if champ_name in champ_cache:
            return champ_cache[champ_name]
        try:
            prof = await ddragon.get_champion_profile(champ_name, patch=patch)
            champ_cache[champ_name] = prof
            return prof
        except ValueError:
            return None

    for match_id in match_ids:
        try:
            detail = await riot_client.get_match_detail(match_id, plat)
        except RiotAPIError as exc:
            logger.warning("Skipping match %s due to Riot API error: %s", match_id, exc)
            stats["skipped"] += 1
            continue

        info = detail.get("info") or {}
        if int(info.get("gameDuration", 0) or 0) < 300:
            stats["skipped"] += 1
            continue

        game_version = str(info.get("gameVersion", ""))
        if current_patch_only and game_version and _extract_major_minor(game_version) != patch_prefix:
            stats["skipped"] += 1
            continue

        participants = info.get("participants") or []
        if len(participants) != 10:
            stats["skipped"] += 1
            continue

        by_team: dict[int, list[dict[str, Any]]] = {}
        for p in participants:
            by_team.setdefault(int(p.get("teamId", 0)), []).append(p)

        stats["matches_processed"] += 1

        for p in participants:
            role = map_team_position_to_role(p.get("teamPosition") or p.get("individualPosition"))
            if role is None:
                continue

            my_profile = await _get_profile(str(p.get("championName", "")))
            if my_profile is None:
                continue

            team_id = int(p.get("teamId", 0))
            enemy_team_participants = [
                other for tid, plist in by_team.items() if tid != team_id for other in plist
            ]
            enemy_profiles: list[ChampionProfile] = []
            for ep in enemy_team_participants:
                eprof = await _get_profile(str(ep.get("championName", "")))
                if eprof is not None:
                    enemy_profiles.append(eprof)

            if len(enemy_profiles) != 5:
                continue

            # Extract final bought items (slots 0..5, ignoring slot 6 trinket and invalid/consumable items)
            bought_items: list[str] = []
            for slot_idx in range(6):
                raw_id = int(p.get(f"item{slot_idx}", 0) or 0)
                if raw_id > 0:
                    item_str = str(raw_id)
                    if item_str in valid_item_ids:
                        bought_items.append(item_str)

            if len(bought_items) < 3:
                continue

            enemy_analysis = analyze_enemy_comp(enemy_profiles)
            enemy_profile_json = enemy_analysis_to_profile_dict(enemy_analysis)

            inserted = await upsert_pro_match_snapshot(
                session,
                match_id=match_id,
                patch=patch,
                champion_id=my_profile.id,
                role=role,
                enemy_profile_json=enemy_profile_json,
                items_json=bought_items,
                win=bool(p.get("win", False)),
            )
            if inserted:
                stats["inserted"] += 1
            else:
                stats["updated"] += 1

    await session.commit()
    return stats


def _resolve_valid_demo_items(
    preferred_ids: list[str],
    valid_items_by_id: dict[str, TaggedItem],
    fallback_pool: list[TaggedItem],
) -> list[str]:
    """Keep preferred item IDs that exist in the active Data Dragon patch; pad with valid patch items."""
    chosen = [item_id for item_id in preferred_ids if item_id in valid_items_by_id]
    seen = set(chosen)
    if len(chosen) < 6:
        for item in fallback_pool:
            if item.item_id not in seen:
                chosen.append(item.item_id)
                seen.add(item.item_id)
            if len(chosen) >= 6:
                break
    return chosen[:6]


async def seed_demo_matches(
    session: AsyncSession,
    ddragon: DataDragonService,
) -> dict[str, int]:
    """Populate ProMatchSnapshot with ~40 realistic synthetic matches using live patch Data Dragon IDs."""
    patch = await ddragon.get_latest_version()
    tagged_items = await ddragon.get_tagged_items(patch=patch)
    valid_items_by_id = {item.item_id: item for item in tagged_items}
    non_boot_items = [item for item in tagged_items if not item.is_boots]

    inserted = 0
    updated = 0

    for entry in _DEMO_SCENARIOS:
        champ_id = str(entry["champion"])
        # Normalize against Data Dragon if present in the dataset; otherwise keep canonical ID
        try:
            prof = await ddragon.get_champion_profile(champ_id, patch=patch)
            champ_id = prof.id
        except ValueError:
            pass

        items_json = _resolve_valid_demo_items(
            list(entry["preferred_items"]),
            valid_items_by_id,
            non_boot_items,
        )
        was_inserted = await upsert_pro_match_snapshot(
            session,
            match_id=str(entry["match_id"]),
            patch=patch,
            champion_id=champ_id,
            role=entry["role"],
            enemy_profile_json=dict(entry["enemy_profile"]),
            items_json=items_json,
            win=bool(entry["win"]),
        )
        if was_inserted:
            inserted += 1
        else:
            updated += 1

    await session.commit()
    return {
        "total_scenarios": len(_DEMO_SCENARIOS),
        "inserted": inserted,
        "updated": updated,
        "patch": patch,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="GoodBuilds Challenger/GM ETL pipeline and demo seeder."
    )
    parser.add_argument(
        "--platform",
        default="kr",
        help="Riot platform routing ID (kr, la2, la1, na1, euw1, br1). Default: kr",
    )
    parser.add_argument(
        "--players",
        type=int,
        default=10,
        help="Number of top Challenger players to scan. Default: 10",
    )
    parser.add_argument(
        "--matches",
        type=int,
        default=5,
        help="Recent SoloQ matches per player. Default: 5",
    )
    parser.add_argument(
        "--all-patches",
        action="store_true",
        help="Include matches from older patches (default filters to current patch).",
    )
    parser.add_argument(
        "--seed-demo",
        action="store_true",
        help="Seed ~40 synthetic Challenger snapshots using real Data Dragon item IDs (no Riot API key required).",
    )
    return parser.parse_args(argv)


async def _run_cli(args: argparse.Namespace) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    settings = get_settings()
    cache = CacheService(redis_url=settings.redis_url)
    ddragon = DataDragonService(cache=cache, settings=settings)

    await init_db()

    try:
        async with AsyncSessionLocal() as session:
            if args.seed_demo:
                result = await seed_demo_matches(session, ddragon)
                logger.info(
                    "Demo seed complete (patch %s): %d inserted, %d updated (%d total).",
                    result["patch"],
                    result["inserted"],
                    result["updated"],
                    result["total_scenarios"],
                )
                return

            riot_client = RiotAPIClient(cache=cache, settings=settings)
            result = await ingest_challenger_matches(
                session,
                riot_client,
                ddragon,
                platform=args.platform,
                players=args.players,
                matches_per_player=args.matches,
                current_patch_only=not args.all_patches,
            )
            logger.info(
                "Challenger ETL complete (%s): %d matches processed, %d snapshots inserted, %d updated, %d skipped.",
                args.platform,
                result["matches_processed"],
                result["inserted"],
                result["updated"],
                result["skipped"],
            )
    finally:
        await cache.close()


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    asyncio.run(_run_cli(args))


if __name__ == "__main__":
    main()
