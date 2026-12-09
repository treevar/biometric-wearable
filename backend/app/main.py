"""Application factory and route registration."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import Settings
from app.db.database import DatabaseConnections
from app.routes.calendar import router as calendar_router
from app.routes.dashboard import router as dashboard_router
from app.routes.health import router as health_router
from app.routes.readiness import router as readiness_router
from app.routes.readings import router as readings_router


PWA_DIRECTORY = Path(__file__).resolve().parent / "pwa_dist"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        try:
            yield
        finally:
            if application.state.databases is not None:
                application.state.databases.close()

    application = FastAPI(
        title="Biometric Schedule Analyzer API",
        version="0.1.0",
        description="Backend for wearable measurements, sleep results, and calendar context.",
        debug=False,
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.databases = (
        DatabaseConnections(settings) if settings.database_configured else None
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    application.include_router(health_router)
    application.include_router(readiness_router)
    application.include_router(readings_router)
    application.include_router(calendar_router)
    application.include_router(dashboard_router)

    application.state.pwa_hosted = (PWA_DIRECTORY / "index.html").is_file()
    if application.state.pwa_hosted:
        application.mount("/", StaticFiles(directory=PWA_DIRECTORY, html=True), name="pwa")

    return application
