"""ORM-модель промокода и типы скидок."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, Numeric, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.model_base import Base, TimestampMixin, UUIDMixin


class DiscountType(StrEnum):
    PERCENT = "percent"
    FIXED = "fixed"


class PromoCode(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "promo_codes"
    __table_args__ = (
        CheckConstraint("discount_value > 0", name="ck_promo_discount_value_positive"),
        CheckConstraint(
            "discount_type != 'percent' OR discount_value <= 100",
            name="ck_promo_percent_discount_max_100",
        ),
        CheckConstraint(
            "max_uses IS NULL OR max_uses > 0",
            name="ck_promo_max_uses_positive",
        ),
        CheckConstraint("used_count >= 0", name="ck_promo_used_count_non_negative"),
        CheckConstraint(
            "min_order_amount IS NULL OR min_order_amount >= 0",
            name="ck_promo_min_order_non_negative",
        ),
        CheckConstraint(
            "valid_from IS NULL OR valid_to IS NULL OR valid_from <= valid_to",
            name="ck_promo_validity_range",
        ),
    )

    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    discount_type: Mapped[DiscountType] = mapped_column(
        SAEnum(
            DiscountType,
            name="discount_type_enum",
            native_enum=True,
            values_callable=lambda values: [value.value for value in values],
        ),
        nullable=False,
    )
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    # Счётчик учитывает промокоды, закреплённые за заказами при checkout;
    # отмена неоплаченного заказа уменьшает его обратно.
    # None означает, что количество использований не ограничено.
    max_uses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    min_order_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
