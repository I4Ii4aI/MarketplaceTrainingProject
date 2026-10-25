"""ORM-модель корзины покупателя."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.model_base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.db.models.cart.cart_item import CartItem
    from app.db.models.user import User


class Cart(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "carts"

    # Один пользователь — одна корзина
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )

    user: Mapped["User"] = relationship()
    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart",
        cascade="all, delete-orphan",
        lazy="selectin",  # Корзина почти всегда читается вместе с позициями
    )
