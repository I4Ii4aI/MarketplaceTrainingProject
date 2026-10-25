"""Настройки приложения и подключений, загружаемые из окружения."""

from functools import lru_cache

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Хранит настройки приложения, загруженные из переменных окружения."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Настройки приложения
    PROJECT_NAME: str = "Marketplace Training"
    VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Подключение к базе данных
    POSTGRES_HOST: str = "postgreshost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "marketplace"
    POSTGRES_PASSWORD: str = "marketplace"
    POSTGRES_DB: str = "marketplace"

    # Параметры безопасности и срок действия токенов
    JWT_SECRET: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Подключение к Redis
    REDIS_HOST: str = "redishost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0

    # Параметры фоновых задач
    WORKER_PAYMENT_TIMEOUT_MINUTES: int = Field(default=15, ge=1)
    WORKER_EXPIRE_ORDERS_INTERVAL_MINUTES: int = Field(default=1, ge=1, le=60)

    # Проверка подписи уведомлений о платежах
    PAYMENT_WEBHOOK_SECRET: str = "super-secret-webhook-key"

    @computed_field
    @property
    def DATABASE_URL(self) -> str:
        """Собрать URL асинхронного подключения к PostgreSQL."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field
    @property
    def REDIS_URL(self) -> str:
        """Собрать URL подключения к Redis."""
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"


@lru_cache
def get_settings() -> Settings:
    """Вернуть кэшированный экземпляр настроек приложения."""
    return Settings()


settings = get_settings()
