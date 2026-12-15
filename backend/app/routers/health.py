"""Health check router: GET /api/health."""

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.database import check_db_health
from app.dependencies import get_cache_service, get_ddragon_service
from app.schemas.models import HealthResponse
from app.services.cache import CacheService
from app.services.ddragon import DataDragonService

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Estado del servicio")
async def get_health(
    ddragon: DataDragonService = Depends(get_ddragon_service),
    cache: CacheService = Depends(get_cache_service),
) -> HealthResponse:
    """Return API status, current Data Dragon patch, and Redis/DB connectivity."""
    settings = get_settings()
    _, redis_status = await cache.ping()
    db_ok, db_status = await check_db_health()

    patch: str | None = None
    try:
        patch = await ddragon.get_latest_version()
    except Exception:
        patch = None

    overall_status = "ok" if (patch is not None and db_ok) else "degraded"
    return HealthResponse(
        status=overall_status,
        version=settings.app_version,
        ddragon_patch=patch,
        redis_status=redis_status,
        database_status="connected (" + db_status + ")" if db_ok else db_status,
    )
