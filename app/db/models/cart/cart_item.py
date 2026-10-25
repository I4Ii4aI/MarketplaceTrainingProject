"""ORM-модель товарной позиции корзины."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.model_base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.db.models.cart.cart_model import Cart
    from app.db.models.catalog.product import Product

class CartItem(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        # Один товар встречается в корзине только один раз
        UniqueConstraint("cart_id", "product_id", name="uq_cart_item_product"),
        CheckConstraint("qty > 0", name="ck_cart_items_qty_positive"),
    )

    cart_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False)

    cart: Mapped["Cart"] = relationship(back_populates="items")
    product: Mapped["Product"] = relationship(lazy="selectin")
