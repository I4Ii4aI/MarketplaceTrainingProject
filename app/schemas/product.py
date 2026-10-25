"""Схемы запросов и ответов для товаров и складских остатков."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field


class InventoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_qty: int
    reserved_qty: int
    sold_qty: int

    @computed_field
    @property
    def available_qty(self) -> int:
        return self.total_qty - self.reserved_qty - self.sold_qty


class ProductBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    category_id: UUID
    is_active: bool = True


class ProductCreate(ProductBase):
    initial_stock: int = Field(ge=0, default=0)


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    category_id: UUID | None = None
    is_active: bool | None = None


class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class ProductWithStock(ProductRead):
    inventory: InventoryRead | None = None


class ProductCatalogRead(ProductRead):
    """Публичное представление товара показывает доступный остаток без складских счётчиков."""

    available_qty: int = 0


class InventoryAdjustRequest(BaseModel):
    delta: int = Field(description="Положительное — приход, отрицательное — списание")


class PaginatedProducts(BaseModel):
    items: list[ProductCatalogRead]
    total: int
    limit: int
    offset: int
