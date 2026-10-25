from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.promo import DiscountType, PromoCode
from app.repositories.promo import PromoCodeRepository


class PromoError(Exception):
    pass


class PromoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.promos = PromoCodeRepository(session)

    def calculate_discount(self, promo: PromoCode, subtotal: Decimal) -> Decimal:
        if (
            promo.min_order_amount is not None
            and subtotal < promo.min_order_amount
        ):
            raise PromoError(f"Minimum order amount is {promo.min_order_amount}")

        if promo.discount_type == DiscountType.FIXED:
            return min(promo.discount_value, subtotal)
        elif promo.discount_type == DiscountType.PERCENT:
            # Скидка 10% = subtotal * 10 / 100. Округляем до копеек.
            discount = (subtotal * promo.discount_value / Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            return min(discount, subtotal)
        return Decimal("0.00")
