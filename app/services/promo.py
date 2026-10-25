"""Проверка промокодов и расчёт суммы скидки."""

from decimal import ROUND_HALF_UP, Decimal

from app.db.models.promo import DiscountType, PromoCode


class PromoError(Exception):
    pass


class PromoService:
    def calculate_discount(
        self,
        promo_code: PromoCode,
        subtotal_amount: Decimal,
    ) -> Decimal:
        """Рассчитать скидку с учётом типа промокода и минимальной суммы заказа."""
        if (
            promo_code.min_order_amount is not None
            and subtotal_amount < promo_code.min_order_amount
        ):
            raise PromoError(
                f"Minimum order amount is {promo_code.min_order_amount}"
            )

        if promo_code.discount_type == DiscountType.FIXED:
            # Фиксированная скидка не может быть больше суммы покупки.
            return min(promo_code.discount_value, subtotal_amount)
        elif promo_code.discount_type == DiscountType.PERCENT:
            # Денежную сумму округляем до копеек и ограничиваем суммой заказа,
            # чтобы скидка не создавала отрицательную стоимость.
            discount = (
                subtotal_amount * promo_code.discount_value / Decimal("100")
            ).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            return min(discount, subtotal_amount)
        return Decimal("0.00")
