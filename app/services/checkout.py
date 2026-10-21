from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.order import Order
from app.repositories.cart import CartRepository
from app.repositories.idempotency import IdempotencyRepository
from app.repositories.inventory import InventoryRepository, OutOfStock
from app.repositories.order import OrderItemData, OrderRepository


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

    async def checkout(
        self,
        user_id: UUID,
        idempotency_key: str,
    ) -> tuple[Order, bool]:
        """Create an order and return it with whether this call created it."""
        if not idempotency_key.strip():
            raise CheckoutError("Idempotency-Key must not be empty")

        existing_order = await self._get_idempotent_order(user_id, idempotency_key)
        if existing_order is not None:
            return existing_order, False

        try:
            # Serialize checkouts for a user's cart. Recheck the key after waiting
            # for the lock so concurrent duplicate requests return the same order.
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
            currency = currencies.pop()

            total_amount = Decimal("0.00")
            order_items: list[OrderItemData] = []
            for cart_item in cart.items:
                product = cart_item.product
                if not product.is_active:
                    raise CheckoutProductUnavailable(f"Product {product.id} is no longer available")

                # The inventory update is atomic. Any later failure rolls it back.
                await self.inventory.reserve(product.id, cart_item.qty)
                subtotal = product.price * cart_item.qty
                total_amount += subtotal
                order_items.append(
                    {
                        "product_id": product.id,
                        "qty": cart_item.qty,
                        "name_snapshot": product.name,
                        "price_snapshot": product.price,
                        "subtotal": subtotal,
                    }
                )

            order = await self.orders.create(
                user_id=user_id,
                total_amount=total_amount,
                currency=currency,
                items=order_items,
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
