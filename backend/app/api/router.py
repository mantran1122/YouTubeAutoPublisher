from fastapi import APIRouter
from app.api.health import router as health_router
from app.api.stats import router as stats_router
from app.api.channels import router as channels_router
from app.api.videos import router as videos_router
from app.api.jobs import router as jobs_router
from app.api.settings import router as settings_router

api_router = APIRouter(prefix="/api")

api_router.include_router(health_router)
api_router.include_router(stats_router)
api_router.include_router(channels_router)
api_router.include_router(videos_router)
api_router.include_router(jobs_router)
api_router.include_router(settings_router)
