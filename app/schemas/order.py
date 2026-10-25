"""Схемы статуса, позиции и ответа заказа."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.order_status import OrderStatus


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    comment: str | None = Field(default=None, max_length=2000)


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    name_snapshot: str
    price_snapshot: Decimal
    qty: int
    subtotal: Decimal


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: OrderStatus
    total_amount: Decimal
    discount_amount: Decimal
    promo_code_id: UUID | None
    currency: str
    created_at: datetime
    items: list[OrderItemRead]
