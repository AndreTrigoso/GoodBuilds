"""Live Game Mode router: GET /api/live/{platform}/{game_name}/{tag_line}."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_ddragon_service, get_recommender, get_riot_client
from app.engine.recommender import SituationalRecommender
from app.models.pro_match import ProMatchSnapshot
from app.schemas.models import (
    ChampionProfile,
    LiveGameResponse,
    LiveParticipant,
    Role,
)
from app.services.ddragon import DataDragonService
from app.services.riot_client import (
    RiotAPIClient,
    RiotAPIError,
    RiotAPIKeyMissingError,
    RiotNotFoundError,
    RiotRateLimitError,
    normalize_platform,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["live"])

# Riot Summoner Spell IDs for heuristic role inference in Spectator-V5
_SPELL_SMITE = 11
_SPELL_EXHAUST = 3
_SPELL_HEAL = 7


def infer_live_role(
    profile: ChampionProfile,
    spell1_id: int | None = None,
    spell2_id: int | None = None,
) -> Role:
    """Infer a player's SoloQ role from summoner spells and champion tags."""
    spells = {spell1_id, spell2_id}
    tags = set(profile.tags)

    if _SPELL_SMITE in spells:
        return "JUNGLE"
    if "Marksman" in tags:
        return "ADC"
    if "Support" in tags and "Mage" not in tags:
        return "SUPPORT"
    if "Support" in tags and _SPELL_EXHAUST in spells:
        return "SUPPORT"
    if "Mage" in tags or "Assassin" in tags:
        return "MID"
    if "Fighter" in tags or "Tank" in tags:
        return "TOP"
    if _SPELL_HEAL in spells:
        return "ADC"
    return "MID"


async def _fetch_pro_snapshots(db: AsyncSession, champion_id: str) -> list[ProMatchSnapshot]:
    try:
        stmt = (
            select(ProMatchSnapshot)
            .where(ProMatchSnapshot.champion_id == champion_id)
            .order_by(ProMatchSnapshot.created_at.desc())
            .limit(300)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
    except Exception as exc:
        logger.warning("ProMatchSnapshot lookup skipped in live mode: %s", exc)
        return []


async def _build_demo_live_game(
    *,
    platform: str,
    game_name: str,
    tag_line: str,
    role_override: Role | None,
    db: AsyncSession,
    ddragon: DataDragonService,
    recommender: SituationalRecommender,
) -> LiveGameResponse:
    """Build a simulated active SoloQ game evaluated by the real hybrid recommendation engine."""
    settings = get_settings()
    patch = await ddragon.get_latest_version()
    tagged_items = await ddragon.get_tagged_items(patch=patch)

    player_riot_id = f"{game_name}#{tag_line}"
    ally_specs = [
        ("TopCarry#LAS", "Darius", False),
        ("JungleDiff#LAS", "JarvanIV", False),
        ("MidGap#LAS", "Ahri", False),
        (player_riot_id, "Jinx", True),
        ("PeelBot#LAS", "Lulu", False),
    ]
    enemy_specs = [
        ("RockSolid#LAS", "Malphite"),
        ("SadMummy#LAS", "Amumu"),
        ("IceQueen#LAS", "Lissandra"),
        ("FourShots#LAS", "Jhin"),
        ("DarkBind#LAS", "Morgana"),
    ]

    ally_team: list[LiveParticipant] = []
    my_profile: ChampionProfile | None = None
    for riot_id, champ_query, is_target in ally_specs:
        prof = await ddragon.get_champion_profile(champ_query, patch=patch)
        if is_target:
            my_profile = prof
        ally_team.append(
            LiveParticipant(
                riot_id=riot_id,
                champion_id=prof.id,
                champion_name=prof.name,
                icon_url=prof.icon_url,
                team_id=100,
                is_target_player=is_target,
            )
        )

    assert my_profile is not None

    enemy_team: list[LiveParticipant] = []
    enemy_profiles: list[ChampionProfile] = []
    for riot_id, champ_query in enemy_specs:
        prof = await ddragon.get_champion_profile(champ_query, patch=patch)
        enemy_profiles.append(prof)
        enemy_team.append(
            LiveParticipant(
                riot_id=riot_id,
                champion_id=prof.id,
                champion_name=prof.name,
                icon_url=prof.icon_url,
                team_id=200,
                is_target_player=False,
            )
        )

    role: Role = role_override or "ADC"
    pro_snapshots = await _fetch_pro_snapshots(db, my_profile.id)

    recommendation = recommender.recommend(
        patch=patch,
        my_champion=my_profile,
        role=role,
        enemy_profiles=enemy_profiles,
        items=tagged_items,
        pro_snapshots=pro_snapshots,
        pro_min_samples=settings.pro_match_min_samples,
        similarity_threshold=settings.pro_match_similarity_threshold,
    )

    return LiveGameResponse(
        is_demo=True,
        platform=platform,
        game_id="DEMO-LIVE-987654321",
        game_mode="CLASSIC",
        game_length_seconds=420,
        player_riot_id=player_riot_id,
        ally_team=ally_team,
        enemy_team=enemy_team,
        recommendation=recommendation,
    )


@router.get(
    "/live/{platform}/{game_name}/{tag_line}",
    response_model=LiveGameResponse,
    summary="Analizar partida activa en tiempo real (Modo En Vivo)",
)
async def get_live_game_recommendation(
    platform: str,
    game_name: str,
    tag_line: str,
    demo: bool = Query(
        default=False,
        description="Si es true, devuelve una partida en vivo simulada sin requerir RIOT_API_KEY.",
    ),
    role: Role | None = Query(
        default=None,
        description="Opcional: forzar el rol del jugador (TOP, JUNGLE, MID, ADC, SUPPORT).",
    ),
    db: AsyncSession = Depends(get_db),
    ddragon: DataDragonService = Depends(get_ddragon_service),
    riot_client: RiotAPIClient = Depends(get_riot_client),
    recommender: SituationalRecommender = Depends(get_recommender),
) -> LiveGameResponse:
    """Lookup an active game via Account-V1 + Spectator-V5 and return full situational recommendations."""
    try:
        plat = normalize_platform(platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if demo:
        try:
            return await _build_demo_live_game(
                platform=plat,
                game_name=game_name,
                tag_line=tag_line,
                role_override=role,
                db=db,
                ddragon=ddragon,
                recommender=recommender,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail=f"No se pudo generar la partida en vivo simulada: {exc}",
            ) from exc

    # 1. Resolve Riot ID -> PUUID via Account-V1
    try:
        account = await riot_client.get_account_by_riot_id(game_name, tag_line, plat)
    except RiotAPIKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc
    except RiotNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontró la cuenta de Riot '{game_name}#{tag_line}' en la región de {plat.upper()}.",
        ) from exc
    except RiotRateLimitError as exc:
        raise HTTPException(status_code=429, detail=exc.message) from exc
    except RiotAPIError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc

    puuid = str(account.get("puuid", ""))
    resolved_riot_id = f"{account.get('gameName', game_name)}#{account.get('tagLine', tag_line)}"

    # 2. Fetch active match via Spectator-V5
    try:
        active_game = await riot_client.get_active_game(puuid, plat)
    except RiotAPIKeyMissingError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc
    except RiotNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=(
                f"El invocador {resolved_riot_id} no está en una partida activa en {plat.upper()} "
                "en este momento. Puedes probar con ?demo=true."
            ),
        ) from exc
    except RiotRateLimitError as exc:
        raise HTTPException(status_code=429, detail=exc.message) from exc
    except RiotAPIError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc

    # 3. Parse participants and resolve champions via Data Dragon
    participants: list[dict[str, Any]] = list(active_game.get("participants") or [])
    target_participant = next((p for p in participants if p.get("puuid") == puuid), None)
    if target_participant is None:
        raise HTTPException(
            status_code=404,
            detail=f"No se pudo identificar a {resolved_riot_id} dentro de los participantes de la partida.",
        )

    target_team_id = int(target_participant.get("teamId", 100))

    try:
        patch = await ddragon.get_latest_version()
        tagged_items = await ddragon.get_tagged_items(patch=patch)

        ally_team: list[LiveParticipant] = []
        enemy_team: list[LiveParticipant] = []
        enemy_profiles: list[ChampionProfile] = []
        enemy_role_pairs: list[tuple[Role, ChampionProfile]] = []
        my_profile: ChampionProfile | None = None

        for p in participants:
            champ_key = p.get("championId")
            prof = await ddragon.get_champion_profile_by_key(champ_key, patch=patch)
            p_riot_id = str(p.get("riotId") or p.get("summonerName") or "Invocador")
            p_team_id = int(p.get("teamId", 100))
            is_target = p.get("puuid") == puuid

            entry = LiveParticipant(
                riot_id=p_riot_id,
                champion_id=prof.id,
                champion_name=prof.name,
                icon_url=prof.icon_url,
                team_id=p_team_id,
                is_target_player=is_target,
            )
            if p_team_id == target_team_id:
                ally_team.append(entry)
                if is_target:
                    my_profile = prof
            else:
                enemy_team.append(entry)
                enemy_profiles.append(prof)
                enemy_inferred = infer_live_role(
                    prof,
                    spell1_id=p.get("spell1Id"),
                    spell2_id=p.get("spell2Id"),
                )
                enemy_role_pairs.append((enemy_inferred, prof))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Error al procesar campeones de la partida en Data Dragon: {exc}",
        ) from exc

    if my_profile is None or not enemy_profiles:
        raise HTTPException(
            status_code=422,
            detail="La partida activa no contiene suficientes participantes válidos para analizar.",
        )

    inferred_role: Role = role or infer_live_role(
        my_profile,
        spell1_id=target_participant.get("spell1Id"),
        spell2_id=target_participant.get("spell2Id"),
    )
    direct_opponent = next(
        (prof for erole, prof in enemy_role_pairs if erole == inferred_role),
        None,
    )

    settings = get_settings()
    pro_snapshots = await _fetch_pro_snapshots(db, my_profile.id)

    recommendation = recommender.recommend(
        patch=patch,
        my_champion=my_profile,
        role=inferred_role,
        enemy_profiles=enemy_profiles,
        items=tagged_items,
        pro_snapshots=pro_snapshots,
        pro_min_samples=settings.pro_match_min_samples,
        similarity_threshold=settings.pro_match_similarity_threshold,
        direct_opponent=direct_opponent,
    )

    return LiveGameResponse(
        is_demo=False,
        platform=plat,
        game_id=str(active_game.get("gameId", "")),
        game_mode=str(active_game.get("gameMode", "CLASSIC")),
        game_length_seconds=int(active_game.get("gameLength", 0) or 0),
        player_riot_id=resolved_riot_id,
        ally_team=ally_team,
        enemy_team=enemy_team,
        recommendation=recommendation,
    )
