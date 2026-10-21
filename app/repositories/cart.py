from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.cart.Cart import Cart
from app.db.models.cart.CartItem import CartItem


class CartRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_user_id(
        self,
        user_id: UUID,
        *,
        for_update: bool = False,
    ) -> Cart | None:
        stmt = (
            select(Cart)
            .where(Cart.user_id == user_id)
            .options(selectinload(Cart.items).selectinload(CartItem.product))
            .execution_options(populate_existing=True)
        )
        if for_update:
            stmt = stmt.with_for_update(of=Cart)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create(self, user_id: UUID) -> Cart:
        cart = Cart(user_id=user_id)
        self.session.add(cart)
        await self.session.flush()
        return cart

    async def get_item(self, cart_id: UUID, product_id: UUID) -> CartItem | None:
        stmt = select(CartItem).where(
            CartItem.cart_id == cart_id,
            CartItem.product_id == product_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_item_by_id(self, item_id: UUID) -> CartItem | None:
        stmt = select(CartItem).where(CartItem.id == item_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def add_item(self, cart_id: UUID, product_id: UUID, qty: int) -> CartItem:
        item = CartItem(cart_id=cart_id, product_id=product_id, qty=qty)
        self.session.add(item)
        await self.session.flush()
        return item

    async def delete_item(self, item: CartItem) -> None:
        await self.session.delete(item)
        await self.session.flush()

    async def clear(self, cart_id: UUID) -> None:
        stmt = delete(CartItem).where(CartItem.cart_id == cart_id)
        await self.session.execute(stmt)
        await self.session.flush()
