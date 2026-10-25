"""Создание FastAPI-приложения и управление временем его работы."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.app_settings import settings
from app.db.database_session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Освободить пул подключений к БД при остановке приложения."""
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    """Создать приложение и подключить маршруты API."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        lifespan=lifespan,
    )
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
