"""Champions metadata router: GET /api/champions."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import get_ddragon_service
from app.schemas.models import ChampionSummary
from app.services.ddragon import DataDragonService

router = APIRouter(prefix="/api", tags=["champions"])


@router.get(
    "/champions",
    response_model=list[ChampionSummary],
    summary="Lista ligera de campeones con íconos oficiales",
)
async def list_champions(
    locale: str = Query(default="es_MX", pattern="^(es_MX|en_US)$"),
    ddragon: DataDragonService = Depends(get_ddragon_service),
) -> list[ChampionSummary]:
    """Return lightweight champion entries with official Data Dragon icon URLs."""
    try:
        return await ddragon.get_champion_summaries(locale=locale)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"No se pudo obtener la lista de campeones desde Data Dragon: {exc}",
        ) from exc
