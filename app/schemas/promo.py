"""Схемы создания промокодов и проверки их параметров."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.db.models.promo import DiscountType


# Схема создания промокода административным пользователем.
class PromoCodeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    discount_type: DiscountType
    discount_value: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    max_uses: int | None = Field(default=None, gt=0)
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    min_order_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("code cannot be blank")
        return normalized

    @model_validator(mode="after")
    def validate_discount_and_dates(self):
        if self.discount_type == DiscountType.PERCENT and self.discount_value >= 100:
            raise ValueError(
                "Percentage discount must be less than 100; free orders are not supported"
            )
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_from > self.valid_to
        ):
            raise ValueError("valid_to must be greater than or equal to valid_from")
        return self
