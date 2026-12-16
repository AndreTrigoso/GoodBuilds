"""FastAPI application entrypoint for GoodBuilds."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.config import get_settings
from app.database import AsyncSessionLocal, init_db
from app.dependencies import get_cache_service, get_ddragon_service
from app.models.pro_match import ProMatchSnapshot
from app.routers import (
    champions_router,
    clash_router,
    health_router,
    live_router,
    recommend_router,
)
from app.scripts.ingest_pro_matches import seed_demo_matches

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB tables, auto-seed demo Challenger data if empty, and clean up on shutdown."""
    settings = get_settings()
    try:
        await init_db()
    except Exception as exc:
        logger.warning("Database initialization skipped on startup: %s", exc)
    else:
        # Skip automatic network seeding during test runs with dependency overrides
        if settings.auto_seed_demo and not app.dependency_overrides:
            try:
                async with AsyncSessionLocal() as session:
                    count = (
                        await session.execute(select(func.count(ProMatchSnapshot.id)))
                    ).scalar_one()
                    if count == 0:
                        result = await seed_demo_matches(session, get_ddragon_service())
                        logger.info(
                            "Auto-seeded %d demo Challenger snapshots (patch %s).",
                            result["inserted"],
                            result["patch"],
                        )
            except Exception as exc:
                logger.warning("Auto-seed skipped on startup: %s", exc)

    yield
    await get_cache_service().close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "API de analítica y recomendación de builds situacionales en tiempo real "
            "para League of Legends (GoodBuilds)."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(champions_router)
    app.include_router(recommend_router)
    app.include_router(live_router)
    app.include_router(clash_router)

    return app


app = create_app()
