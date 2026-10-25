from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.order import Order, OrderStatusHistory
from app.domain.OrderStatus import (
    OrderStatus,
    ensure_can_transition,
)
from app.repositories.inventory import InventoryOperationError, InventoryRepository
from app.repositories.order import OrderRepository
from app.repositories.promo import PromoCodeRepository


class OrderError(Exception):
    pass


class OrderNotFound(OrderError):
    pass


class OrderInventoryError(OrderError):
    pass


class OrderService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.orders = OrderRepository(session)
        self.inventory = InventoryRepository(session)
        self.promos = PromoCodeRepository(session)

    async def get_order(self, order_id: UUID, user_id: UUID | None = None) -> Order:
        order = await self.orders.get(order_id)
        if order is None or (user_id is not None and order.user_id != user_id):
            raise OrderNotFound(order_id)
        return order

    async def list_user_orders(self, user_id: UUID) -> list[Order]:
        return await self.orders.list_by_user(user_id)

    async def cancel_own_order(self, order_id: UUID, user_id: UUID) -> Order:
        order = await self.orders.get(order_id, for_update=True)
        if order is None or order.user_id != user_id:
            raise OrderNotFound(order_id)
        return await self.transition(order_id, OrderStatus.CANCELLED)

    async def transition(
        self,
        order_id: UUID,
        to_status: OrderStatus,
        comment: str | None = None,
    ) -> Order:
        order = await self.orders.get(order_id, for_update=True)
        if order is None:
            raise OrderNotFound(order_id)

        from_status = order.status
        ensure_can_transition(from_status, to_status)

        try:
            await self._apply_inventory_effects(order, from_status, to_status)
            order.status = to_status
            self.session.add(
                OrderStatusHistory(
                    order_id=order.id,
                    status=to_status,
                    comment=comment or f"Transitioned from {from_status.value}",
                )
            )
            await self.session.commit()
        except InventoryOperationError as exc:
            await self.session.rollback()
            raise OrderInventoryError(str(exc)) from exc
        except Exception:
            await self.session.rollback()
            raise

        updated_order = await self.orders.get(order_id)
        if updated_order is None:
            raise RuntimeError("Order disappeared after status update")
        return updated_order

    async def _apply_inventory_effects(
        self,
        order: Order,
        from_status: OrderStatus,
        to_status: OrderStatus,
    ) -> None:
        if from_status == OrderStatus.PENDING_PAYMENT and to_status == OrderStatus.PAID:
            for item in order.items:
                await self.inventory.commit_sale(item.product_id, item.qty)
        elif from_status == OrderStatus.PENDING_PAYMENT and to_status == OrderStatus.CANCELLED:
            for item in order.items:
                await self.inventory.release(item.product_id, item.qty)
            if order.promo_code_id is not None:
                await self.promos.release_use(order.promo_code_id)
        elif to_status == OrderStatus.REFUNDED:
            # TODO: restock only after the warehouse confirms physical receipt.
            for item in order.items:
                await self.inventory.refund_sale(item.product_id, item.qty)
