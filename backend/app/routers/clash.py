"""Clash Scout & Real-Time Draft router: POST /api/clash/analyze."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from app.dependencies import get_ddragon_service
from app.schemas.models import ClashAnalyzeRequest, ClashAnalyzeResponse
from app.services.clash_engine import analyze_clash_draft, build_demo_clash_payload
from app.services.ddragon import DataDragonService

router = APIRouter(prefix="/api/clash", tags=["clash"])


@router.post(
    "/analyze",
    response_model=ClashAnalyzeResponse,
    summary="Analizar scouting de Clash y recomendar bans/picks en tiempo real",
)
async def analyze_clash(
    demo: bool = Query(
        default=False,
        description="Si es true, evalúa un escenario realista de Clash precargado.",
    ),
    payload: ClashAnalyzeRequest | None = Body(default=None),
    ddragon: DataDragonService = Depends(get_ddragon_service),
) -> ClashAnalyzeResponse:
    """Calculate Top 5 target bans and Top 2 picks per open ally role from scouted profiles."""
    if demo:
        allies, enemies, draft_state = build_demo_clash_payload()
        # Allow optional live draft overrides even on demo teams
        if payload and payload.draft_state is not None:
            draft_state = payload.draft_state
    else:
        if payload is None or (not payload.allies and not payload.enemies):
            raise HTTPException(
                status_code=400,
                detail="Debes enviar perfiles de `allies` y/o `enemies`, o usar ?demo=true.",
            )
        allies = payload.allies
        enemies = payload.enemies
        draft_state = payload.draft_state

    try:
        return await analyze_clash_draft(
            allies=allies,
            enemies=enemies,
            draft_state=draft_state,
            ddragon=ddragon,
            is_demo=demo,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Error al analizar el draft de Clash: {exc}",
        ) from exc
