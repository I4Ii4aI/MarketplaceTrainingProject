"""ORM-модель складских остатков товара."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.model_base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.db.models.catalog.product import Product


class Inventory(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "inventory"
    # Единицы делятся на резерв, продажу и доступный остаток; ограничения БД
    # сохраняют этот инвариант даже при ошибках прикладного кода.
    __table_args__ = (
        CheckConstraint(
            "reserved_qty + sold_qty <= total_qty",
            name="ck_inventory_qty_consistency",
        ),
        CheckConstraint("total_qty >= 0", name="ck_inventory_total_non_negative"),
        CheckConstraint("reserved_qty >= 0", name="ck_inventory_reserved_non_negative"),
        CheckConstraint("sold_qty >= 0", name="ck_inventory_sold_non_negative"),
    )

    product_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    total_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sold_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    product: Mapped["Product"] = relationship(back_populates="inventory")

    @property
    def available_qty(self) -> int:
        return self.total_qty - self.reserved_qty - self.sold_qty
