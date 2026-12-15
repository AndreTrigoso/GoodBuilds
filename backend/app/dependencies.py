"""Shared FastAPI dependencies and singleton service accessors."""

from functools import lru_cache

from app.config import get_settings
from app.engine.recommender import SituationalRecommender
from app.services.cache import CacheService
from app.services.ddragon import DataDragonService
from app.services.riot_client import RiotAPIClient


@lru_cache
def get_cache_service() -> CacheService:
    settings = get_settings()
    return CacheService(redis_url=settings.redis_url)


@lru_cache
def get_ddragon_service() -> DataDragonService:
    return DataDragonService(cache=get_cache_service(), settings=get_settings())


@lru_cache
def get_riot_client() -> RiotAPIClient:
    return RiotAPIClient(cache=get_cache_service(), settings=get_settings())


@lru_cache
def get_recommender() -> SituationalRecommender:
    return SituationalRecommender()
