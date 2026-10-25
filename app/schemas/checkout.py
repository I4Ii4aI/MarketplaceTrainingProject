"""Схема запроса оформления заказа и нормализация промокода."""

from pydantic import BaseModel, Field, field_validator


class CheckoutRequest(BaseModel):
    promo_code: str | None = Field(default=None, min_length=1, max_length=50)

    @field_validator("promo_code")
    @classmethod
    def normalize_promo_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("promo_code cannot be blank")
        return normalized
