from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Refund
from app.domain.OrderStatus import OrderStatus
from app.domain.PaymentStatus import PaymentStatus
from app.domain.RefundStatus import RefundStatus, ensure_can_transition
from app.repositories.order import OrderRepository
from app.repositories.payment import PaymentRepository
from app.repositories.refund import RefundRepository
from app.services.order import OrderService


class RefundError(Exception):
    pass


class RefundService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.refunds = RefundRepository(session)
        self.payments = PaymentRepository(session)
        self.orders = OrderRepository(session)
        self.order_service = OrderService(session)

    async def request_refund(
        self, order_id: UUID, user_id: UUID, amount: Decimal, reason: str
    ) -> Refund:
        order = await self.orders.get(order_id)
        if not order or order.user_id != user_id:
            raise RefundError("Order not found")

        # Lock the payment before calculating remaining refundable amount. This
        # serializes concurrent refund requests for the same payment.
        payment = await self.payments.get_by_order(order_id, for_update=True)
        if not payment or payment.status != PaymentStatus.SUCCEEDED:
            raise RefundError("Payment not found or not successful")

        order = await self.orders.get(order_id, for_update=True)
        if order is None or order.user_id != user_id:
            raise RefundError("Order not found")
        if order.status not in {
            OrderStatus.PAID,
            OrderStatus.ASSEMBLING,
            OrderStatus.SHIPPED,
            OrderStatus.DELIVERED,
        }:
            raise RefundError(f"Refund is not allowed for order in {order.status} state")

        reserved_amount = await self.refunds.get_reserved_amount(payment.id)
        max_refundable = payment.amount - reserved_amount

        if amount > max_refundable:
            raise RefundError(f"Cannot refund {amount}. Max refundable is {max_refundable}")

        try:
            refund = await self.refunds.create(
                payment_id=payment.id,
                amount=amount,
                reason=reason,
                status=RefundStatus.REQUESTED,
            )
            await self.session.commit()
            return refund
        except Exception:
            await self.session.rollback()
            raise

    async def approve_refund(self, refund_id: UUID) -> Refund:
        """Вызывается менеджером/финансистом. Отправляет запрос провайдеру."""
        refund = await self.refunds.get(refund_id, for_update=True)
        if not refund or refund.status != RefundStatus.REQUESTED:
            raise RefundError("Refund not found or already processed")

        ensure_can_transition(refund.status, RefundStatus.PROCESSING)

        # В реальности здесь был бы вызов MockProvider.create_refund()
        # Провайдер вернул бы нам external_id
        refund.status = RefundStatus.PROCESSING
        refund.external_id = f"mock_ref_{refund.id.hex}"

        try:
            await self.session.commit()
            return refund
        except Exception:
            await self.session.rollback()
            raise

    async def handle_successful_refund(self, external_refund_id: str) -> None:
        """Вызывается из webhook'а, когда деньги реально ушли клиенту."""
        refund = await self.refunds.get_by_external_id(external_refund_id, for_update=True)
        if not refund:
            raise RefundError("Refund not found")
        if refund.status == RefundStatus.SUCCEEDED:
            return
        if refund.status != RefundStatus.PROCESSING:
            raise RefundError("Refund is not processing")

        ensure_can_transition(refund.status, RefundStatus.SUCCEEDED)

        payment = await self.payments.get_by_id(refund.payment_id, for_update=True)
        if not payment:
            raise RefundError("Payment not found")
        if payment.status != PaymentStatus.SUCCEEDED:
            raise RefundError("Cannot refund an unsuccessful payment")

        refund.status = RefundStatus.SUCCEEDED
        await self.session.flush()

        total_succeeded = await self.refunds.get_total_succeeded(payment.id)
        if total_succeeded >= payment.amount:
            # In this first version, a completed full monetary refund means the
            # whole order is returned. OrderService performs the stock change
            # exactly once; partial refunds do not restock every item.
            order = await self.orders.get(payment.order_id, for_update=True)
            if order is None:
                raise RefundError("Order not found")
            if order.status != OrderStatus.REFUNDED:
                await self.order_service.transition(
                    order.id,
                    OrderStatus.REFUNDED,
                    comment="Order fully refunded",
                )

    async def handle_failed_refund(self, external_refund_id: str) -> None:
        refund = await self.refunds.get_by_external_id(external_refund_id, for_update=True)
        if not refund:
            raise RefundError("Refund not found")
        if refund.status == RefundStatus.FAILED:
            return
        if refund.status != RefundStatus.PROCESSING:
            raise RefundError("Refund is not processing")

        ensure_can_transition(refund.status, RefundStatus.FAILED)

        refund.status = RefundStatus.FAILED
        await self.session.flush()
