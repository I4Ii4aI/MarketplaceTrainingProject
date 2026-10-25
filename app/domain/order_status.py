"""Статусы заказа и допустимые переходы между ними."""

from enum import StrEnum


class OrderStatus(StrEnum):
    """Состояния заказа, сохраняемые в базе данных и возвращаемые API."""
    PENDING_PAYMENT = "pending_payment"
    PAID = "paid"
    ASSEMBLING = "assembling"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


# Матрица не даёт пропустить обязательные этапы заказа; отменённый и полностью
# возвращённый заказ являются конечными состояниями.
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING_PAYMENT: {OrderStatus.PAID, OrderStatus.CANCELLED},
    OrderStatus.PAID: {OrderStatus.ASSEMBLING, OrderStatus.REFUNDED},
    OrderStatus.ASSEMBLING: {OrderStatus.SHIPPED, OrderStatus.REFUNDED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED, OrderStatus.REFUNDED},
    OrderStatus.DELIVERED: {OrderStatus.REFUNDED},
    OrderStatus.CANCELLED: set(),
    OrderStatus.REFUNDED: set(),
}


class InvalidOrderTransitionError(Exception):
    """Запрошенный переход заказа не разрешён бизнес-правилами."""
    def __init__(self, from_status: OrderStatus, to_status: OrderStatus) -> None:
        super().__init__(f"Cannot transition order from {from_status} to {to_status}")
        self.from_status = from_status
        self.to_status = to_status


def can_transition(from_status: OrderStatus, to_status: OrderStatus) -> bool:
    """Проверить, разрешён ли переход заказа между указанными статусами."""
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())


def ensure_can_transition(from_status: OrderStatus, to_status: OrderStatus) -> None:
    """Выбросить InvalidOrderTransitionError, если переход запрещён."""
    if not can_transition(from_status, to_status):
        raise InvalidOrderTransitionError(from_status, to_status)
