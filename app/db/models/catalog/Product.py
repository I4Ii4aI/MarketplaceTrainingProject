"""ORM-модель товара каталога."""

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.model_base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.db.models.catalog import Category, Inventory


class Product(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "products"
    
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # TODO: заменить фиксированную валюту по умолчанию на настройку или правило каталога.
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("categories.id", 
        ondelete="RESTRICT"),
        nullable=False,
        index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    category: Mapped["Category"] = relationship(back_populates="products")
    inventory: Mapped["Inventory | None"] = relationship(
        back_populates="product",
        uselist=False,
        cascade="all, delete-orphan",
    )


