"""Запросы и изменения заказов, позиций заказа и истории статусов."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TypedDict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.order import Order, OrderItem, OrderStatusHistory
from app.domain.order_status import OrderStatus


class OrderItemData(TypedDict):
    product_id: UUID
    quantity: int
    name_snapshot: str
    price_snapshot: Decimal
    subtotal: Decimal


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, order_id: UUID, *, for_update: bool = False) -> Order | None:
        statement = (
            select(Order)
            .where(Order.id == order_id)
            .options(
                selectinload(Order.items),
                selectinload(Order.status_history),
            )
        )
        if for_update:
            statement = statement.with_for_update(of=Order)
            # Обновляем уже загруженный объект, чтобы переход статуса использовал
            # версию строки, защищённую блокировкой.
            statement = statement.execution_options(populate_existing=True)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def list_by_user(self, user_id: UUID) -> list[Order]:
        statement = (
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .options(selectinload(Order.items))
        )
        return list((await self.session.execute(statement)).scalars().all())

    async def create(
        self,
        *,
        user_id: UUID,
        total_amount: Decimal,
        currency: str,
        items: Sequence[OrderItemData],
        promo_code_id: UUID | None = None,
        discount_amount: Decimal = Decimal("0.00"),
    ) -> Order:
        order = Order(
            user_id=user_id,
            status=OrderStatus.PENDING_PAYMENT,
            total_amount=total_amount,
            currency=currency,
            promo_code_id=promo_code_id,
            discount_amount=discount_amount,
        )
        self.session.add(order)
        await self.session.flush()

        for item_data in items:
            self.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=item_data["product_id"],
                    qty=item_data["quantity"],
                    name_snapshot=item_data["name_snapshot"],
                    price_snapshot=item_data["price_snapshot"],
                    subtotal=item_data["subtotal"],
                )
            )

        self.session.add(
            OrderStatusHistory(
                order_id=order.id,
                status=OrderStatus.PENDING_PAYMENT,
                comment="Order created from cart",
            )
        )
        await self.session.flush()
        return order


    async def get_expired_pending_orders(self, timeout_minutes: int) -> list[Order]:
        cutoff_time = datetime.now(UTC) - timedelta(minutes=timeout_minutes)

        statement = (
            select(Order)
            .where(
                Order.status == OrderStatus.PENDING_PAYMENT,
                Order.created_at < cutoff_time,
            )
            # Воркер меняет статус и освобождает резерв для каждой строки заказа.
            .options(selectinload(Order.items))
        )
        return list((await self.session.execute(statement)).scalars().all())
