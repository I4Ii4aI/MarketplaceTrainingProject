"""Атомарное оформление заказа, применение промокода и резервирование остатков."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.order import Order
from app.repositories.cart import CartRepository
from app.repositories.idempotency import IdempotencyRepository
from app.repositories.inventory import InventoryOutOfStockError, InventoryRepository
from app.repositories.order import OrderItemData, OrderRepository
from app.repositories.promo import PromoCodeRepository
from app.services.promo import PromoError, PromoService


class CheckoutError(Exception):
    pass


class EmptyCartError(CheckoutError):
    pass


class CheckoutProductUnavailableError(CheckoutError):
    pass


class CheckoutCurrencyMismatchError(CheckoutError):
    pass


class CheckoutOutOfStockError(CheckoutError):
    """Оформление заказа невозможно из-за недостаточного складского остатка."""

    def __init__(self, product_id: UUID, requested: int) -> None:
        super().__init__(f"Product {product_id}: not enough stock (requested {requested})")
        self.product_id = product_id
        self.requested = requested


class CheckoutService:
    """Создаёт заказы и согласованно резервирует товары и промокоды."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.carts = CartRepository(session)
        self.orders = OrderRepository(session)
        self.inventory = InventoryRepository(session)
        self.idempotency = IdempotencyRepository(session)
        self.promo_codes = PromoCodeRepository(session)
        self.promo_service = PromoService()

    async def checkout(
        self,
        user_id: UUID,
        idempotency_key: str,
        promo_code: str | None = None,
    ) -> tuple[Order, bool]:
        """Создать заказ, применить промокод и зарезервировать остатки одной транзакцией."""
        if not idempotency_key.strip():
            raise CheckoutError("Idempotency-Key must not be empty")

        normalized_promo_code = promo_code.strip().upper() if promo_code else None
        existing_order = await self._get_idempotent_order(user_id, idempotency_key)
        if existing_order is not None:
            return existing_order, False

        try:
            # Ключ проверяется до блокировки для быстрого ответа на обычный повтор.
            # Повторная проверка после блокировки закрывает гонку: второй запрос
            # мог ждать, пока первый завершал заказ с тем же ключом.
            cart = await self.carts.get_by_user_id(user_id, for_update=True)
            existing_order = await self._get_idempotent_order(user_id, idempotency_key)
            if existing_order is not None:
                return existing_order, False

            if cart is None or not cart.items:
                raise EmptyCartError("Cart is empty")

            # Один заказ хранит одну сумму и валюту, поэтому смешивать валюты нельзя.
            currencies = {item.product.currency for item in cart.items}
            if len(currencies) != 1:
                raise CheckoutCurrencyMismatchError(
                    "All products in an order must use the same currency"
                )

            order_items_data: list[OrderItemData] = []
            subtotal_amount = Decimal("0.00")
            for cart_item in cart.items:
                item_subtotal = cart_item.product.price * cart_item.qty
                subtotal_amount += item_subtotal
                # Снимки фиксируют цену и название на момент покупки, даже если
                # карточка товара будет изменена после оформления заказа.
                order_items_data.append(
                    {
                        "product_id": cart_item.product.id,
                        "quantity": cart_item.qty,
                        "name_snapshot": cart_item.product.name,
                        "price_snapshot": cart_item.product.price,
                        "subtotal": item_subtotal,
                    }
                )

            applied_promo_code = None
            discount_amount = Decimal("0.00")
            if normalized_promo_code:
                # Использование промокода резервируется при оформлении, чтобы
                # параллельные заказы не превысили лимит. При любой ошибке ниже
                # транзакция откатится и это использование тоже освободится.
                applied_promo_code = await self.promo_codes.apply_promo_code(
                    normalized_promo_code
                )
                if applied_promo_code is None:
                    raise CheckoutError("Promo code is invalid, expired, or out of uses")
                try:
                    discount_amount = self.promo_service.calculate_discount(
                        applied_promo_code,
                        subtotal_amount,
                    )
                except PromoError as error:
                    raise CheckoutError(str(error)) from error

            final_total = subtotal_amount - discount_amount
            if final_total <= 0:
                # Платёжный сценарий требует положительную сумму; бесплатные
                # заказы пока не поддерживаются.
                raise CheckoutError(
                    "Promo code cannot reduce the order total to zero; "
                    "free orders are not supported"
                )

            # До подтверждения платежа товар удерживается в резерве и недоступен
            # другим покупателям, но ещё не считается проданным.
            for cart_item in cart.items:
                await self.inventory.reserve(cart_item.product.id, cart_item.qty)

            order = await self.orders.create(
                user_id=user_id,
                total_amount=final_total,
                currency=next(iter(currencies)),
                items=order_items_data,
                promo_code_id=applied_promo_code.id if applied_promo_code else None,
                discount_amount=discount_amount,
            )
            await self.carts.clear(cart.id)
            await self.idempotency.save(
                user_id,
                idempotency_key,
                {"id": str(order.id)},
            )
            # Заказ, резервы, очистка корзины и ключ повтора фиксируются вместе:
            # нельзя сохранить заказ без его резерва или списать корзину без заказа.
            await self.session.commit()
        except InventoryOutOfStockError as error:
            await self.session.rollback()
            raise CheckoutOutOfStockError(error.product_id, error.requested) from error
        except Exception:
            await self.session.rollback()
            raise

        created_order = await self.orders.get(order.id)
        if created_order is None:
            raise RuntimeError("Order disappeared after commit")
        return created_order, True

    async def _get_idempotent_order(
        self,
        user_id: UUID,
        idempotency_key: str,
    ) -> Order | None:
        """Найти заказ, ранее созданный с тем же ключом идемпотентности."""
        record = await self.idempotency.get(user_id, idempotency_key)
        if record is None:
            return None
        order_id = UUID(record.response_body["id"])
        order = await self.orders.get(order_id)
        if order is None:
            raise CheckoutError("Idempotent order not found")
        return order
