"""Проверка и обработка уведомлений от платёжного провайдера."""

import json
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.order_status import InvalidOrderTransitionError, OrderStatus
from app.domain.payment_status import PaymentStatus, ensure_can_transition
from app.integrations.payment_provider import MockPaymentProvider
from app.repositories.payment import PaymentRepository
from app.repositories.webhook import WebhookRepository
from app.services.order import OrderService
from app.services.refund import RefundError, RefundService


class WebhookError(Exception):
    pass


class WebhookService:
    """Проверяет подпись, идемпотентность и применяет события провайдера."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.webhooks = WebhookRepository(session)
        self.payments = PaymentRepository(session)
        self.order_service = OrderService(session)

    async def process_provider_webhook(self, payload_bytes: bytes, signature: str) -> None:
        """Проверить и применить уведомление об оплате или возврате."""
        # Подпись проверяется до разбора и записи события: недоверенное тело
        # не должно менять ни платёж, ни заказ.
        if not MockPaymentProvider.verify_signature(payload_bytes, signature):
            raise WebhookError("Invalid signature")

        try:
            payload = json.loads(payload_bytes)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise WebhookError("Invalid JSON payload") from error
        if not isinstance(payload, dict):
            raise WebhookError("Webhook payload must be a JSON object")

        event_id = payload.get("event_id")
        event_type = payload.get("type")
        event_data = payload.get("data", {})

        if not isinstance(event_id, str) or not event_id.strip():
            raise WebhookError("Missing event_id")
        if not isinstance(event_data, dict):
            raise WebhookError("Webhook data must be a JSON object")
        if event_type not in {
            "payment_succeeded",
            "payment_failed",
            "refund_succeeded",
            "refund_failed",
        }:
            raise WebhookError("Unsupported webhook event type")

        # Провайдер может повторять доставку до подтверждения. Уже обработанное
        # событие завершаем без повторного изменения заказа или платежа.
        existing = await self.webhooks.get_by_external_id("mock", event_id)
        if existing:
            return

        # Уникальный индекс разрешает гонку двух доставок одного event_id: только
        # один запрос сможет зарегистрировать событие для обработки.
        try:
            event = await self.webhooks.create(
                provider="mock", external_id=event_id, payload=payload
            )
        except IntegrityError:
            await self.session.rollback()
            return

        try:
            if event_type in {"refund_succeeded", "refund_failed"}:
                external_refund_id = event_data.get("refund_external_id")
                if not isinstance(external_refund_id, str) or not external_refund_id:
                    raise WebhookError("Missing refund_external_id")
                refund_service = RefundService(self.session)
                if event_type == "refund_succeeded":
                    await refund_service.mark_refund_succeeded(external_refund_id)
                else:
                    await refund_service.mark_refund_failed(external_refund_id)
            else:
                external_payment_id = event_data.get("payment_external_id")
                if not isinstance(external_payment_id, str) or not external_payment_id:
                    raise WebhookError("Missing payment_external_id")
                payment = await self.payments.get_by_external_id(external_payment_id)
                if not payment:
                    raise WebhookError(f"Payment {external_payment_id} not found")

                if payment.status == PaymentStatus.PENDING and event_type == "payment_succeeded":
                    ensure_can_transition(payment.status, PaymentStatus.SUCCEEDED)
                    payment.status = PaymentStatus.SUCCEEDED
                    try:
                        await self.order_service.transition_order_status(
                            payment.order_id,
                            OrderStatus.PAID,
                        )
                    except InvalidOrderTransitionError as error:
                        raise WebhookError("Order cannot be marked paid") from error
                elif payment.status == PaymentStatus.PENDING and event_type == "payment_failed":
                    ensure_can_transition(payment.status, PaymentStatus.FAILED)
                    payment.status = PaymentStatus.FAILED


            # Отметка и бизнес-изменения коммитятся вместе. При ошибке откатится
            # и событие, чтобы провайдер мог безопасно повторить доставку.
            event.processed_at = datetime.now(UTC)
            await self.session.commit()
        except Exception as error:
            await self.session.rollback()
            if isinstance(error, WebhookError):
                raise
            if isinstance(error, RefundError):
                raise WebhookError(str(error)) from error
            raise

