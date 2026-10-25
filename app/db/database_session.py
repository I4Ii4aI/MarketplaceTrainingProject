"""Создание движка SQLAlchemy, фабрики асинхронных сессий и зависимости сессии для запроса."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.app_settings import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,
    # Позже эти значения можно вынести в настройки окружения для разных стендов.
    pool_size=10,
    max_overflow=20,
)

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Выдать сессию на запрос и закрыть её после ответа.

    Сессия общая для зависимостей этого запроса, а подтверждение бизнес-транзакции
    оставлено сервисам, которые знают, когда операция действительно успешна.
    """
    async with async_session_factory() as session:
        yield session




