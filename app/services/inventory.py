from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog.Inventory import Inventory
from app.repositories.inventory import (
    InventoryOperationError,
    InventoryRepository,
    OutOfStock,
)
from app.repositories.product import ProductRepository


class InventoryServiceError(Exception):
    pass


class InventoryProductNotFound(InventoryServiceError):
    pass


class InventoryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.inventory = InventoryRepository(session)
        self.products = ProductRepository(session)

    async def get(self, product_id: UUID) -> Inventory:
        inventory = await self.inventory.get(product_id)
        if inventory is None:
            raise InventoryProductNotFound(product_id)
        return inventory

    async def adjust(self, product_id: UUID, delta: int) -> Inventory:
        """Ручная корректировка total_qty. Только для admin/warehouse."""
        product = await self.products.get(product_id)
        if product is None:
            raise InventoryProductNotFound(product_id)

        inventory = await self.inventory.adjust(product_id, delta)
        await self.session.commit()
        return inventory

    async def reserve(self, product_id: UUID, qty: int) -> None:
        """
        Зарезервировать qty единиц. Бросает OutOfStock, если не хватает.
        Внимание: НЕ коммитит — управление транзакцией остаётся за вызывающим кодом.
        """
        await self.inventory.reserve(product_id, qty)

    async def release(self, product_id: UUID, qty: int) -> None:
        """Снять резерв. НЕ коммитит."""
        await self.inventory.release(product_id, qty)

    async def commit_sale(self, product_id: UUID, qty: int) -> None:
        """Резерв → продажа. НЕ коммитит."""
        await self.inventory.commit_sale(product_id, qty)