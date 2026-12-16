"""Recommendation & presets router: POST /api/recommend and GET /api/presets."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_ddragon_service, get_recommender
from app.engine.recommender import SituationalRecommender
from app.models.pro_match import ProMatchSnapshot
from app.schemas.models import (
    PresetScenario,
    RecommendationRequest,
    RecommendationResponse,
)
from app.services.ddragon import DataDragonService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["recommendations"])

PRESET_SCENARIOS: list[PresetScenario] = [
    PresetScenario(
        id="full-ad-two-tanks",
        title="Contra Full AD + 2 Tanques",
        description=(
            "Composición enemiga 100% daño físico con doble línea frontal pesada. "
            "Ideal para probar Punteras de Acero Revestidas, Armadura y penetración anti-tanque."
        ),
        my_champion="Jinx",
        role="ADC",
        enemy_team=["Sion", "JarvanIV", "Zed", "Caitlyn", "Poppy"],
    ),
    PresetScenario(
        id="extreme-healing",
        title="Contra Composición de Curación Extrema",
        description=(
            "Equipo enemigo basado en curaciones masivas (Aatrox, Vladimir, Soraka y Warwick). "
            "Prioriza Heridas Graves con recomendación temprana del componente de 800 oro."
        ),
        my_champion="Jinx",
        role="ADC",
        enemy_team=["Aatrox", "Warwick", "Vladimir", "Caitlyn", "Soraka"],
    ),
    PresetScenario(
        id="full-ap-heavy-cc",
        title="Contra Full AP + Mucho CC",
        description=(
            "Composición con 80% daño mágico y 4 fuentes de control de masas duro. "
            "Prioriza Resistencia Mágica, Botas de Mercurio y limpieza/Tenacidad."
        ),
        my_champion="Jinx",
        role="ADC",
        enemy_team=["Malphite", "Amumu", "Lissandra", "Jhin", "Morgana"],
    ),
]


@router.get(
    "/presets",
    response_model=list[PresetScenario],
    summary="Escenarios de ejemplo listos para probar con 1 clic",
)
async def get_presets() -> list[PresetScenario]:
    """Return 3 pre-configured enemy composition scenarios."""
    return PRESET_SCENARIOS


@router.post(
    "/recommend",
    response_model=RecommendationResponse,
    summary="Recomendar build situacional de 6 ítems",
)
async def recommend_build(
    payload: RecommendationRequest,
    db: AsyncSession = Depends(get_db),
    ddragon: DataDragonService = Depends(get_ddragon_service),
    recommender: SituationalRecommender = Depends(get_recommender),
) -> RecommendationResponse:
    """Analyze the enemy team and return a 6-item situational build with explanations.

    Prioritizes Challenger/GM `ProMatchSnapshot` data if enough matching games exist
    in the database, automatically falling back to the Data Dragon situational engine.
    """
    settings = get_settings()

    try:
        patch = await ddragon.get_latest_version()
        my_profile = await ddragon.get_champion_profile(payload.my_champion, patch=patch)
        enemy_profiles = [
            await ddragon.get_champion_profile(enemy, patch=patch)
            for enemy in payload.enemy_team
        ]
        tagged_items = await ddragon.get_tagged_items(patch=patch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Error al consultar datos de Data Dragon: {exc}",
        ) from exc

    # Query ProMatchSnapshot for high-elo data (filter by champion_id; recommender prefers exact role match)
    pro_snapshots: list[ProMatchSnapshot] = []
    try:
        stmt = (
            select(ProMatchSnapshot)
            .where(ProMatchSnapshot.champion_id == my_profile.id)
            .order_by(ProMatchSnapshot.created_at.desc())
            .limit(300)
        )
        result = await db.execute(stmt)
        pro_snapshots = list(result.scalars().all())
    except Exception as exc:
        logger.warning("ProMatchSnapshot query skipped (falling back to Data Dragon engine): %s", exc)

    return recommender.recommend(
        patch=patch,
        my_champion=my_profile,
        role=payload.role,
        enemy_profiles=enemy_profiles,
        items=tagged_items,
        pro_snapshots=pro_snapshots,
        pro_min_samples=settings.pro_match_min_samples,
        similarity_threshold=settings.pro_match_similarity_threshold,
        live_state=payload.live_state,
    )
