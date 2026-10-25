"""ORM-модель платежа и его связи с заказом."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.model_base import Base, TimestampMixin, UUIDMixin
from app.db.models.payments.payment_status_type import PAYMENT_STATUS_DB_TYPE
from app.domain.payment_status import PaymentStatus

if TYPE_CHECKING:
    from app.db.models.order import Order


class Payment(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        UniqueConstraint("external_id", name="uq_payments_external_id"),
    )

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[PaymentStatus] = mapped_column(
        PAYMENT_STATUS_DB_TYPE,
        nullable=False,
        default=PaymentStatus.PENDING,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    provider: Mapped[str] = mapped_column(String(50), nullable=False, default="mock")
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    order: Mapped[Order] = relationship()
