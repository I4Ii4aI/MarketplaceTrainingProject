from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.Pay.Payment import Payment
from app.domain.OrderStatus import OrderStatus
from app.domain.PaymentStatus import PaymentStatus
from app.integrations.payment_provider import MockPaymentProvider
from app.repositories.order import OrderRepository
from app.repositories.payment import PaymentRepository


class PaymentError(Exception):
    pass


class PaymentOrderNotFound(PaymentError):
    pass


class PaymentNotAllowed(PaymentError):
    pass


class PaymentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.payments = PaymentRepository(session)
        self.orders = OrderRepository(session)
        self.provider = MockPaymentProvider()

    async def initiate_payment(self, order_id: UUID, user_id: UUID) -> Payment:
        order = await self.orders.get(order_id)
        if order is None or order.user_id != user_id:
            raise PaymentOrderNotFound("Order not found")

        if order.status != OrderStatus.PENDING_PAYMENT:
            raise PaymentNotAllowed(f"Order is in {order.status} state, cannot pay")

        existing_payment = await self.payments.get_by_order(order.id)
        if existing_payment is not None and existing_payment.status == PaymentStatus.PENDING:
            return existing_payment

        # Создаём транзакцию у провайдера
        external_id = self.provider.create_payment(order.total_amount, order.currency)

        payment = await self.payments.create(
            order_id=order.id,
            amount=order.total_amount,
            currency=order.currency,
            external_id=external_id,
        )
        await self.session.commit()

        # В реальной системе здесь мы бы вернули URL на страницу оплаты провайдера.
        # В Mock мы просто возвращаем запись.
        return payment
