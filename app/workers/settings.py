from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from app.workers.tasks.expire_orders import cancel_unpaid_orders


def get_redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(settings.REDIS_URL)

class WorkerSettings:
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
