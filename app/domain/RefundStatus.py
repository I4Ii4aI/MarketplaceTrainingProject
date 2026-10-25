from enum import StrEnum


class RefundStatus(StrEnum):
    REQUESTED = "requested"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

ALLOWED_TRANSITIONS: dict[RefundStatus, set[RefundStatus]] = {
    RefundStatus.REQUESTED: {RefundStatus.PROCESSING, RefundStatus.FAILED},
    RefundStatus.PROCESSING: {RefundStatus.SUCCEEDED, RefundStatus.FAILED},
    RefundStatus.SUCCEEDED: set(),
    RefundStatus.FAILED: set(),
}

class InvalidRefundTransition(Exception):
    def __init__(self, from_status_refund: RefundStatus, to_status_refund: RefundStatus):
        super().__init__(f"Cannot transition from {from_status_refund} to {to_status_refund}")
        self.from_status = from_status_refund
        self.to_status = to_status_refund


def can_transition(from_status: RefundStatus, to_status: RefundStatus) -> bool:
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())


def ensure_can_transition(from_status: RefundStatus, to_status: RefundStatus) -> None:
    if not can_transition(from_status, to_status):
        raise InvalidRefundTransition(from_status, to_status)