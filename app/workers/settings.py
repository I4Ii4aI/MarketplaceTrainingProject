"""Настройки планировщика фоновых задач ARQ."""

from arq import cron
from arq.connections import RedisSettings

from app.core.app_settings import settings
from app.workers.tasks.expire_orders import cancel_unpaid_orders


def get_redis_settings() -> RedisSettings:
    """Создать настройки Redis для подключения ARQ к очереди задач."""
    return RedisSettings.from_dsn(settings.REDIS_URL)

class WorkerSettings:
    """Определяет фоновые задачи, очередь Redis и расписание ARQ."""

    redis_settings = get_redis_settings()
    functions = [cancel_unpaid_orders]
    cron_jobs = [
        cron(
            cancel_unpaid_orders,
            minute=set(
                range(0, 60, settings.WORKER_EXPIRE_ORDERS_INTERVAL_MINUTES)
            ),
        )
    ]
