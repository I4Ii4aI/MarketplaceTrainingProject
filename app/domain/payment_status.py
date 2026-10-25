"""Статусы платежа и допустимые переходы между ними."""

from enum import StrEnum


class PaymentStatus(StrEnum):
    """Состояния платежа, сохраняемые в базе данных и возвращаемые API."""
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


# Платёж может завершиться только из состояния ожидания; результат провайдера
# после этого не должен повторно менять его состояние.
ALLOWED_TRANSITIONS: dict[PaymentStatus, set[PaymentStatus]] = {
    PaymentStatus.PENDING: {PaymentStatus.SUCCEEDED, PaymentStatus.FAILED},
    PaymentStatus.SUCCEEDED: set(),
    PaymentStatus.FAILED: set(),
}


class InvalidPaymentTransitionError(Exception):
    """Запрошенный переход платежа не разрешён бизнес-правилами."""
    def __init__(self, from_status: PaymentStatus, to_status: PaymentStatus) -> None:
        super().__init__(f"Cannot transition payment from {from_status} to {to_status}")
        self.from_status = from_status
        self.to_status = to_status


def can_transition(from_status: PaymentStatus, to_status: PaymentStatus) -> bool:
    """Проверить, разрешён ли переход платежа между указанными статусами."""
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())


def ensure_can_transition(from_status: PaymentStatus, to_status: PaymentStatus) -> None:
    """Выбросить InvalidPaymentTransitionError, если переход запрещён."""
    if not can_transition(from_status, to_status):
        raise InvalidPaymentTransitionError(from_status, to_status)
