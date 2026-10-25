"""Интерфейс и тестовая реализация платёжного провайдера."""

import hashlib
import hmac
from decimal import Decimal
from uuid import uuid4

from app.core.app_settings import settings


class MockPaymentProvider:
    """Имитирует минимальные операции внешнего платёжного провайдера."""

    def create_payment(self, amount: Decimal, currency: str) -> str:
        """Вернуть внешний идентификатор созданной транзакции."""
        return f"mock_pay_{uuid4().hex}"

    @staticmethod
    def generate_signature(payload_bytes: bytes) -> str:
        """Сформировать HMAC-SHA256 подпись тела уведомления."""
        secret = settings.PAYMENT_WEBHOOK_SECRET.encode()
        return hmac.new(secret, payload_bytes, hashlib.sha256).hexdigest()

    @staticmethod
    def verify_signature(payload_bytes: bytes, signature: str) -> bool:
        """Проверить подпись сравнением с постоянным временем выполнения."""
        expected = MockPaymentProvider.generate_signature(payload_bytes)
        return hmac.compare_digest(expected, signature)
