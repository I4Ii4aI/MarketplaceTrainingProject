"""Бизнес-правила подачи и обработки возвратов средств."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Refund
from app.domain.order_status import OrderStatus
from app.domain.payment_status import PaymentStatus
from app.domain.refund_status import RefundStatus, ensure_can_transition
from app.repositories.order import OrderRepository
from app.repositories.payment import PaymentRepository
from app.repositories.refund import RefundRepository
from app.services.order import OrderService


class RefundError(Exception):
    pass


class RefundService:
    """Управляет запросами возврата и согласованием операций с провайдером."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.refunds = RefundRepository(session)
        self.payments = PaymentRepository(session)
        self.orders = OrderRepository(session)
        self.order_service = OrderService(session)

    async def request_refund(
        self, order_id: UUID, user_id: UUID, amount: Decimal, reason: str
    ) -> Refund:
        """Создать возврат в пределах не возвращённой суммы платежа."""
        order = await self.orders.get(order_id)
        if not order or order.user_id != user_id:
            raise RefundError("Order not found")

        # Блокировка платежа не даёт параллельным запросам превысить доступную
        # к возврату сумму.
        payment = await self.payments.get_by_order(order_id, for_update=True)
        if not payment or payment.status != PaymentStatus.SUCCEEDED:
            raise RefundError("Payment not found or not successful")

        # После блокировки платежа блокируем и заказ: возврат не должен
        # пересечься с отменой или другим изменением его статуса.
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
        # В лимит входят уже завершённые и ещё обрабатываемые возвраты: пока
        # провайдер не ответил, та же сумма не может быть запрошена повторно.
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
        """Передать запрошенный возврат платёжному провайдеру на обработку."""
        refund = await self.refunds.get(refund_id, for_update=True)
        if not refund or refund.status != RefundStatus.REQUESTED:
            raise RefundError("Refund not found or already processed")

        ensure_can_transition(refund.status, RefundStatus.PROCESSING)

        # В тестовой интеграции имитируем ответ провайдера; в рабочей версии
        # здесь будет реальный запрос и сохранение возвращённого им идентификатора.
        refund.status = RefundStatus.PROCESSING
        refund.external_id = f"mock_ref_{refund.id.hex}"

        try:
            await self.session.commit()
            return refund
        except Exception:
            await self.session.rollback()
            raise

    async def mark_refund_succeeded(self, external_refund_id: str) -> None:
        """Зафиксировать успешный возврат после уведомления провайдера."""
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

        # Сначала обновляем возврат, чтобы последующий подсчёт уже включал
        # текущую операцию в сумму успешных возвратов.
        refund.status = RefundStatus.SUCCEEDED
        await self.session.flush()

        total_succeeded = await self.refunds.get_total_succeeded(payment.id)
        if total_succeeded >= payment.amount:
            # Статус всего заказа меняется только после возврата полной суммы;
            # частичные возвраты не должны автоматически вернуть весь товар.
            order = await self.orders.get(payment.order_id, for_update=True)
            if order is None:
                raise RefundError("Order not found")
            if order.status != OrderStatus.REFUNDED:
                await self.order_service.transition_order_status(
                    order.id,
                    OrderStatus.REFUNDED,
                    comment="Order fully refunded",
                )

    async def mark_refund_failed(self, external_refund_id: str) -> None:
        """Зафиксировать отказ провайдера при возврате денежных средств."""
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
