import logging
from typing import Any

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.domain.OrderStatus import InvalidOrderTransition, OrderStatus
from app.repositories.order import OrderRepository
from app.services.order import OrderError, OrderService

logger = logging.getLogger(__name__)


async def cancel_unpaid_orders(ctx: dict[str, Any]) -> None:
    # ARQ supplies the normal app session factory; tests can inject one bound to
    # the isolated test database through ctx.
    session_factory = ctx.get("session_factory", AsyncSessionLocal)
    timeout_minutes = ctx.get(
        "payment_timeout_minutes",
        settings.WORKER_PAYMENT_TIMEOUT_MINUTES,
    )

    async with session_factory() as session:
        repo = OrderRepository(session)
        expired_orders = await repo.get_expired_pending_orders(timeout_minutes)

        if not expired_orders:
            return

        logger.info("Found %s expired unpaid orders; cancelling", len(expired_orders))

        service = OrderService(session)
        for order in expired_orders:
            try:
                await service.transition(
                    order_id=order.id,
                    to_status=OrderStatus.CANCELLED,
                    comment="Cancelled automatically due to payment timeout",
                )
                logger.info("Cancelled expired order %s", order.id)
            except (OrderError, InvalidOrderTransition) as exc:
                # The order may have changed after the expiry query. The service
                # locks and re-reads it before applying the transition.
                logger.warning("Skipping order %s: %s", order.id, exc)
                await session.rollback()
            except Exception:
                logger.exception("Failed to cancel expired order %s", order.id)
                await session.rollback()
