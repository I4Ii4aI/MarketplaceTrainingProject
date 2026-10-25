"""Статусы возврата и допустимые переходы между ними."""

from enum import StrEnum


class RefundStatus(StrEnum):
    """Состояния возврата денежных средств."""
    REQUESTED = "requested"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

# Запрошенный возврат либо отправляется в обработку, либо завершается отказом;
# финальный результат провайдера является конечным.
ALLOWED_TRANSITIONS: dict[RefundStatus, set[RefundStatus]] = {
    RefundStatus.REQUESTED: {RefundStatus.PROCESSING, RefundStatus.FAILED},
    RefundStatus.PROCESSING: {RefundStatus.SUCCEEDED, RefundStatus.FAILED},
    RefundStatus.SUCCEEDED: set(),
    RefundStatus.FAILED: set(),
}

class InvalidRefundTransitionError(Exception):
    """Запрошенный переход возврата не разрешён бизнес-правилами."""
    def __init__(self, from_status: RefundStatus, to_status: RefundStatus):
        super().__init__(f"Cannot transition from {from_status} to {to_status}")
        self.from_status = from_status
        self.to_status = to_status


def can_transition(from_status: RefundStatus, to_status: RefundStatus) -> bool:
    """Проверить, разрешён ли переход возврата между указанными статусами."""
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())


def ensure_can_transition(from_status: RefundStatus, to_status: RefundStatus) -> None:
    """Выбросить InvalidRefundTransitionError, если переход запрещён."""
    if not can_transition(from_status, to_status):
        raise InvalidRefundTransitionError(from_status, to_status)
