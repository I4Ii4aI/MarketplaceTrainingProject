"""ORM-модель заказа и его основных сумм."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.model_base import Base, TimestampMixin, UUIDMixin
from app.db.models.order.order_status_type import ORDER_STATUS_DB_TYPE
from app.domain.order_status import OrderStatus

if TYPE_CHECKING:
    from app.db.models.order.order_item import OrderItem
    from app.db.models.order.order_status_history import OrderStatusHistory
    from app.db.models.user import User


class Order(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "orders"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[OrderStatus] = mapped_column(
        ORDER_STATUS_DB_TYPE,
        nullable=False,
        default=OrderStatus.PENDING_PAYMENT,
        index=True,
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")

    user: Mapped[User] = relationship()
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    status_history: Mapped[list[OrderStatusHistory]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.created_at",
        lazy="selectin",
    )
    promo_code_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(
            "promo_codes.id",
            name="fk_orders_promo_code_id_promo_codes",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )
    # Сумма скидки хранится в заказе как снимок расчёта на момент оформления.
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
