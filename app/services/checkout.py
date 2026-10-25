from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.order import Order
from app.repositories.cart import CartRepository
from app.repositories.idempotency import IdempotencyRepository
from app.repositories.inventory import InventoryRepository, OutOfStock
from app.repositories.order import OrderItemData, OrderRepository
from app.repositories.promo import PromoCodeRepository
from app.services.promo import PromoError, PromoService


class CheckoutError(Exception):
    pass


class EmptyCartError(CheckoutError):
    pass


class CheckoutProductUnavailable(CheckoutError):
    pass


class CheckoutCurrencyMismatch(CheckoutError):
    pass


class CheckoutOutOfStock(CheckoutError):
    def __init__(self, product_id: UUID, requested: int) -> None:
        super().__init__(f"Product {product_id}: not enough stock (requested {requested})")
        self.product_id = product_id
        self.requested = requested


class CheckoutService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.carts = CartRepository(session)
        self.orders = OrderRepository(session)
        self.inventory = InventoryRepository(session)
        self.idempotency = IdempotencyRepository(session)
        self.promos = PromoCodeRepository(session)
        self.promo_service = PromoService(session)

    async def checkout(
        self,
        user_id: UUID,
        idempotency_key: str,
        promo_code: str | None = None,
    ) -> tuple[Order, bool]:
        """Create an order, apply an optional promo, and reserve its stock atomically."""
        if not idempotency_key.strip():
            raise CheckoutError("Idempotency-Key must not be empty")

        normalized_code = promo_code.strip().upper() if promo_code else None
        existing_order = await self._get_idempotent_order(user_id, idempotency_key)
        if existing_order is not None:
            return existing_order, False

        try:
            # Serialize checkouts for this user's cart. Recheck idempotency after waiting.
            cart = await self.carts.get_by_user_id(user_id, for_update=True)
            existing_order = await self._get_idempotent_order(user_id, idempotency_key)
            if existing_order is not None:
                return existing_order, False

            if cart is None or not cart.items:
                raise EmptyCartError("Cart is empty")

            currencies = {item.product.currency for item in cart.items}
            if len(currencies) != 1:
                raise CheckoutCurrencyMismatch(
                    "All products in an order must use the same currency"
                )

            order_items_data: list[OrderItemData] = []
            subtotal_amount = Decimal("0.00")
            for cart_item in cart.items:
                item_subtotal = cart_item.product.price * cart_item.qty
                subtotal_amount += item_subtotal
                order_items_data.append(
                    {
                        "product_id": cart_item.product.id,
                        "qty": cart_item.qty,
                        "name_snapshot": cart_item.product.name,
                        "price_snapshot": cart_item.product.price,
                        "subtotal": item_subtotal,
                    }
                )

            applied_promo = None
            discount_amount = Decimal("0.00")
            if normalized_code:
                # The conditional UPDATE reserves a use inside this transaction.
                applied_promo = await self.promos.apply_promo_code(normalized_code)
                if applied_promo is None:
                    raise CheckoutError("Promo code is invalid, expired, or out of uses")
                try:
                    discount_amount = self.promo_service.calculate_discount(
                        applied_promo, subtotal_amount
                    )
                except PromoError as exc:
                    raise CheckoutError(str(exc)) from exc

            final_total = subtotal_amount - discount_amount
            if final_total <= 0:
                raise CheckoutError(
                    "Promo code cannot reduce the order total to zero; "
                    "free orders are not supported"
                )

            for cart_item in cart.items:
                await self.inventory.reserve(cart_item.product.id, cart_item.qty)

            order = await self.orders.create(
                user_id=user_id,
                total_amount=final_total,
                currency=next(iter(currencies)),
                items=order_items_data,
                promo_code_id=applied_promo.id if applied_promo else None,
                discount_amount=discount_amount,
            )
            await self.carts.clear(cart.id)
            await self.idempotency.save(
                user_id,
                idempotency_key,
                {"id": str(order.id)},
            )
            await self.session.commit()
        except OutOfStock as exc:
            await self.session.rollback()
            raise CheckoutOutOfStock(exc.product_id, exc.requested) from exc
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
        record = await self.idempotency.get(user_id, idempotency_key)
        if record is None:
            return None
        order_id = UUID(record.response_body["id"])
        order = await self.orders.get(order_id)
        if order is None:
            raise CheckoutError("Idempotent order not found")
        return order
