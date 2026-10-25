"""Схемы запросов и ответов для корзины и её товарных позиций."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.product import ProductRead


class CartItemAdd(BaseModel):
    product_id: UUID
    qty: int = Field(gt=0)


class CartItemUpdate(BaseModel):
    qty: int = Field(gt=0)


class CartItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product: ProductRead
    qty: int

    @computed_field
    @property
    def subtotal(self) -> Decimal:
        return self.product.price * self.qty


class CartRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    items: list[CartItemRead] = []

    @computed_field
    @property
    def total(self) -> Decimal:
        return sum((item.subtotal for item in self.items), Decimal("0.00"))

    @computed_field
    @property
    def total_items(self) -> int:
        return sum(item.qty for item in self.items)