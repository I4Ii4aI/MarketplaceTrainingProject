"""Фоновая задача отмены неоплаченных заказов с истёкшим сроком ожидания."""

import logging
from typing import Any

from app.core.app_settings import settings
from app.db.database_session import async_session_factory
from app.domain.order_status import InvalidOrderTransitionError, OrderStatus
from app.repositories.order import OrderRepository
from app.services.order import OrderError, OrderService

logger = logging.getLogger(__name__)


async def cancel_unpaid_orders(context: dict[str, Any]) -> None:
    """Отменить просроченные неоплаченные заказы и освободить их резервы."""
    # В рабочем процессе используется основная фабрика сессий; тесты могут
    # передать фабрику, привязанную к изолированной базе данных.
    session_factory = context.get("session_factory", async_session_factory)
    timeout_minutes = context.get(
        "payment_timeout_minutes",
        settings.WORKER_PAYMENT_TIMEOUT_MINUTES,
    )

    async with session_factory() as session:
        repository = OrderRepository(session)
        expired_orders = await repository.get_expired_pending_orders(timeout_minutes)

        if not expired_orders:
            return

        logger.info("Found %s expired unpaid orders; cancelling", len(expired_orders))

        service = OrderService(session)
        for order in expired_orders:
            try:
                # Выборка могла устареть, пока шла обработка других заказов;
                # переход повторно проверяет текущий статус под блокировкой.
                await service.transition_order_status(
                    order_id=order.id,
                    to_status=OrderStatus.CANCELLED,
                    comment="Cancelled automatically due to payment timeout",
                )
                logger.info("Cancelled expired order %s", order.id)
            except (OrderError, InvalidOrderTransitionError) as error:
                # Статус мог измениться после выборки. Сервис блокирует заказ
                # и перечитывает его перед сменой статуса.
                logger.warning("Skipping order %s: %s", order.id, error)
                await session.rollback()
            except Exception:
                logger.exception("Failed to cancel expired order %s", order.id)
                await session.rollback()
