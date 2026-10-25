"""Схема ответа с информацией о платеже."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.domain.payment_status import PaymentStatus


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID
    status: PaymentStatus
    amount: Decimal
    currency: str
    provider: str
    external_id: str | None
    created_at: datetime
