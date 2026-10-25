from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog.Inventory import Inventory


class OutOfStock(Exception):
    def __init__(self, product_id: UUID, requested: int) -> None:
        super().__init__(f"Product {product_id}: not enough stock (requested {requested})")
        self.product_id = product_id
        self.requested = requested


class InventoryOperationError(Exception):
    """Для случаев, когда инвариант нарушен: release/commit без reserve и т.п."""


class InventoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, product_id: UUID) -> Inventory | None:
        stmt = select(Inventory).where(Inventory.product_id == product_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create(self, product_id: UUID, total_qty: int) -> Inventory:
        inv = Inventory(product_id=product_id, total_qty=total_qty)
        self.session.add(inv)
        await self.session.flush()
        return inv

    async def reserve(self, product_id: UUID, qty: int) -> None:
        """Атомарно резервирует qty единиц. Бросает OutOfStock, если не хватает."""
        if qty <= 0:
            raise ValueError("qty must be positive")

        stmt = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.total_qty - Inventory.reserved_qty - Inventory.sold_qty >= qty,
            )
            .values(reserved_qty=Inventory.reserved_qty + qty)
        )
        result = await self.session.execute(stmt)
        if result.rowcount != 1:
            raise OutOfStock(product_id, qty)

    async def release(self, product_id: UUID, qty: int) -> None:
        """Атомарно снимает резерв (например, при отмене заказа)."""
        if qty <= 0:
            raise ValueError("qty must be positive")

        stmt = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.reserved_qty >= qty,
            )
            .values(reserved_qty=Inventory.reserved_qty - qty)
        )
        result = await self.session.execute(stmt)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot release {qty} (reserved is less)"
            )

    async def commit_sale(self, product_id: UUID, qty: int) -> None:
        """Резерв → продажа (например, при оплате заказа)."""
        if qty <= 0:
            raise ValueError("qty must be positive")

        stmt = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.reserved_qty >= qty,
            )
            .values(
                reserved_qty=Inventory.reserved_qty - qty,
                sold_qty=Inventory.sold_qty + qty,
            )
        )
        result = await self.session.execute(stmt)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot commit sale of {qty} " f"(reserved is less)"
            )

    async def refund_sale(self, product_id: UUID, qty: int) -> None:
        """Move a sold quantity back to available stock after an accepted return."""
        if qty <= 0:
            raise ValueError("qty must be positive")

        stmt = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.sold_qty >= qty,
            )
            .values(sold_qty=Inventory.sold_qty - qty)
        )
        result = await self.session.execute(stmt)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot refund sale of {qty} " f"(sold quantity is less)"
            )

    async def adjust(self, product_id: UUID, delta: int) -> Inventory:
        """Ручная корректировка total_qty (инвентаризация, приход, списание)."""
        # Блокируем строку, чтобы между чтением и записью никто не влез.
        stmt = select(Inventory).where(Inventory.product_id == product_id).with_for_update()
        inv = (await self.session.execute(stmt)).scalar_one_or_none()
        if inv is None:
            raise InventoryOperationError(f"Product {product_id}: inventory not found")

        new_total = inv.total_qty + delta
        if new_total < inv.reserved_qty + inv.sold_qty:
            raise InventoryOperationError(
                f"Product {product_id}: cannot set total to {new_total}, "
                f"reserved+sold is {inv.reserved_qty + inv.sold_qty}"
            )
        inv.total_qty = new_total
        await self.session.flush()
        return inv

    async def get_many(self, product_ids: list[UUID]) -> dict[UUID, Inventory]:
        """Bulk-загрузка складов по списку product_id. Возвращает map."""
        if not product_ids:
            return {}
        stmt = select(Inventory).where(Inventory.product_id.in_(product_ids))
        rows = (await self.session.execute(stmt)).scalars().all()
        return {inv.product_id: inv for inv in rows}


    async def restock(self, product_id: UUID, qty: int) -> None:
        """Возвращает товар из sold_qty обратно в доступное количество."""
        if qty <= 0:
            raise ValueError("qty must be positive")

        stmt = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.sold_qty >= qty,
            )
            .values(sold_qty=Inventory.sold_qty - qty)
        )
        result = await self.session.execute(stmt)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot restock {qty} (sold is less)"
            )
