"""Application factory and route registration."""

from fastapi import FastAPI

from app.config import Settings
from app.routes.health import router as health_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()
    application = FastAPI(
        title="Biometric Schedule Analyzer API",
        version="0.1.0",
        description="Backend for wearable measurements, sleep results, and calendar context.",
        debug=False,
    )
    application.state.settings = settings
    application.include_router(health_router)
    return application
