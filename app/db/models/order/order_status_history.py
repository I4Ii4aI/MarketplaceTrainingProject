"""ORM-модель записи истории изменения статуса заказа."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.model_base import Base, TimestampMixin, UUIDMixin
from app.db.models.order.order_status_type import ORDER_STATUS_DB_TYPE
from app.domain.order_status import OrderStatus

if TYPE_CHECKING:
    from app.db.models.order.order_model import Order


class OrderStatusHistory(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "order_status_history"

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[OrderStatus] = mapped_column(ORDER_STATUS_DB_TYPE, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    order: Mapped[Order] = relationship(back_populates="status_history")
