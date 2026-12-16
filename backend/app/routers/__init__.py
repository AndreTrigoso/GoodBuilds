"""REST API routers."""

from app.routers.champions import router as champions_router
from app.routers.clash import router as clash_router
from app.routers.health import router as health_router
from app.routers.live import router as live_router
from app.routers.recommend import router as recommend_router

__all__ = [
    "champions_router",
    "clash_router",
    "health_router",
    "live_router",
    "recommend_router",
]
