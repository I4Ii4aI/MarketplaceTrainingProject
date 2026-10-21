from enum import StrEnum


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


ALLOWED_TRANSITIONS: dict[PaymentStatus, set[PaymentStatus]] = {
    PaymentStatus.PENDING: {PaymentStatus.SUCCEEDED, PaymentStatus.FAILED},
    PaymentStatus.SUCCEEDED: set(),
    PaymentStatus.FAILED: set(),
}


class InvalidPaymentTransaction(Exception):
    def __init__(self, from_status_pay: PaymentStatus, to_status_pay: PaymentStatus) -> None:
        super().__init__(f"Cannot transition payment from {from_status_pay} to {to_status_pay}")
        self.from_status = from_status_pay
        self.to_status = to_status_pay


def can_transition(from_status: PaymentStatus, to_status: PaymentStatus) -> bool:
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())


def ensure_can_transition(from_status: PaymentStatus, to_status: PaymentStatus) -> None:
    if not can_transition(from_status, to_status):
        raise InvalidPaymentTransaction(from_status, to_status)
