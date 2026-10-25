"""Бизнес-операции и проверки перед созданием платежа."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.payments.payment import Payment
from app.domain.order_status import OrderStatus
from app.domain.payment_status import PaymentStatus
from app.integrations.payment_provider import MockPaymentProvider
from app.repositories.order import OrderRepository
from app.repositories.payment import PaymentRepository


class PaymentError(Exception):
    pass


class PaymentOrderNotFoundError(PaymentError):
    pass


class PaymentNotAllowedError(PaymentError):
    pass


class PaymentService:
    """Проверяет заказ и создаёт связанную платёжную транзакцию."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.payments = PaymentRepository(session)
        self.orders = OrderRepository(session)
        self.provider = MockPaymentProvider()

    async def initiate_payment(self, order_id: UUID, user_id: UUID) -> Payment:
        """Создать платёж, если пользователь владеет неоплаченным заказом."""
        order = await self.orders.get(order_id)
        if order is None or order.user_id != user_id:
            raise PaymentOrderNotFoundError("Order not found")

        if order.status != OrderStatus.PENDING_PAYMENT:
            raise PaymentNotAllowedError(f"Order is in {order.status} state, cannot pay")

        existing_payment = await self.payments.get_by_order(order.id)
        if existing_payment is not None and existing_payment.status == PaymentStatus.PENDING:
            # Повтор запроса после сетевого тайм-аута возвращает ту же попытку,
            # вместо создания второго платежа у провайдера.
            return existing_payment

        # Создаём транзакцию у платёжного провайдера.
        external_id = self.provider.create_payment(order.total_amount, order.currency)

        payment = await self.payments.create(
            order_id=order.id,
            amount=order.total_amount,
            currency=order.currency,
            external_id=external_id,
        )
        await self.session.commit()

        # В рабочей интеграции клиенту будет возвращена ссылка на страницу оплаты.
        return payment
