from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.cart import Cart
from app.repositories.cart import CartRepository
from app.repositories.inventory import InventoryRepository
from app.repositories.product import ProductRepository


class CartError(Exception):
    pass


class CartProductNotFound(CartError):
    pass


class CartItemNotFound(CartError):
    pass


class CartOutOfStock(CartError):
    def __init__(self, product_id: UUID, requested: int) -> None:
        super().__init__(
            f"Product {product_id}: not enough stock (requested {requested})"
        )


class CartService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.carts = CartRepository(session)
        self.products = ProductRepository(session)
        self.inventory = InventoryRepository(session)

    async def get_or_create_cart(self, user_id: UUID) -> Cart:
        cart = await self.carts.get_by_user_id(user_id)
        if cart is None:
            await self.carts.create(user_id)
            await self.session.commit()
            # Перечитываем, чтобы подтянулись items (пока пустые, но это для консистентности)
            cart = await self.carts.get_by_user_id(user_id)
        if cart is None:
            raise RuntimeError("Cart disappeared after creation")
        return cart

    async def add_item(self, user_id: UUID, product_id: UUID, qty: int) -> Cart:
        product = await self.products.get(product_id, load_inventory=False)
        if product is None or not product.is_active:
            raise CartProductNotFound(product_id)

        inventory = await self.inventory.get(product_id)
        if inventory is None:
            raise CartError(f"Product {product_id} has no inventory record")

        cart = await self.get_or_create_cart(user_id)
        existing = await self.carts.get_item(cart.id, product_id)

        # Считаем итоговое количество: то, что уже в корзине + добавляемое
        current_qty = existing.qty if existing else 0
        new_qty = current_qty + qty

        # Валидация: нельзя положить больше, чем есть на складе
        if new_qty > inventory.available_qty:
            raise CartOutOfStock(product_id, new_qty)

        if existing:
            existing.qty = new_qty
        else:
            await self.carts.add_item(cart.id, product_id, qty)

        await self.session.commit()
        return await self.carts.get_by_user_id(user_id)  # type: ignore[return-value]

    async def update_item(self, user_id: UUID, item_id: UUID, qty: int) -> Cart:
        cart = await self.get_or_create_cart(user_id)
        item = await self.carts.get_item_by_id(item_id)

        if item is None or item.cart_id != cart.id:
            raise CartItemNotFound(item_id)

        product = await self.products.get(item.product_id, load_inventory=False)
        if product is None:
            raise CartProductNotFound(item.product_id)

        inventory = await self.inventory.get(item.product_id)
        if inventory is None:
            raise CartProductNotFound(item.product_id)

        if qty > inventory.available_qty:
            raise CartOutOfStock(item.product_id, qty)

        item.qty = qty
        await self.session.commit()
        return await self.carts.get_by_user_id(user_id)  # type: ignore[return-value]

    async def remove_item(self, user_id: UUID, item_id: UUID) -> Cart:
        cart = await self.get_or_create_cart(user_id)
        item = await self.carts.get_item_by_id(item_id)

        if item is None or item.cart_id != cart.id:
            raise CartItemNotFound(item_id)

        await self.carts.delete_item(item)
        await self.session.commit()
        return await self.carts.get_by_user_id(user_id)  # type: ignore[return-value]

    async def clear_cart(self, user_id: UUID) -> Cart:
        cart = await self.get_or_create_cart(user_id)
        await self.carts.clear(cart.id)
        await self.session.commit()
        return await self.carts.get_by_user_id(user_id)  # type: ignore[return-value]
