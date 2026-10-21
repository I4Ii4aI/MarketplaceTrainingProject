import hashlib
import hmac
from decimal import Decimal
from uuid import uuid4

from app.core.config import settings


class MockPaymentProvider:
    """
    Эмулятор внешней платежной системы.
    """

    def create_payment(self, amount: Decimal, currency: str) -> str:
        """Возвращает external_id (номер транзакции в системе провайдера)."""
        return f"mock_pay_{uuid4().hex}"

    @staticmethod
    def generate_signature(payload_bytes: bytes) -> str:
        """Генерирует HMAC-SHA256 подпись (как это делает Stripe)."""
        secret = settings.PAYMENT_WEBHOOK_SECRET.encode()
        return hmac.new(secret, payload_bytes, hashlib.sha256).hexdigest()

    @staticmethod
    def verify_signature(payload_bytes: bytes, signature: str) -> bool:
        """Проверяет подпись."""
        expected = MockPaymentProvider.generate_signature(payload_bytes)
        return hmac.compare_digest(expected, signature)
