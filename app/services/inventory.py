"""Бизнес-операции чтения и изменения складских остатков."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog.inventory import Inventory
from app.repositories.inventory import (
    InventoryRepository,
)
from app.repositories.product import ProductRepository


class InventoryServiceError(Exception):
    pass


class InventoryProductNotFoundError(InventoryServiceError):
    pass


class InventoryService:
    """Координирует складские операции и границы их транзакций."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.inventory = InventoryRepository(session)
        self.products = ProductRepository(session)

    async def get(self, product_id: UUID) -> Inventory:
        """Вернуть складскую запись товара или сообщить, что её нет."""
        inventory = await self.inventory.get(product_id)
        if inventory is None:
            raise InventoryProductNotFoundError(product_id)
        return inventory

    async def adjust(self, product_id: UUID, quantity_change: int) -> Inventory:
        """Изменить общее количество товара при инвентаризации или поступлении."""
        product = await self.products.get(product_id)
        if product is None:
            raise InventoryProductNotFoundError(product_id)

        inventory = await self.inventory.adjust(product_id, quantity_change)
        await self.session.commit()
        return inventory

    async def reserve(self, product_id: UUID, quantity: int) -> None:
        """
        Зарезервировать указанное количество товара.

        При нехватке остатка выбрасывает InventoryOutOfStockError. Транзакцию
        фиксирует вызывающий сервис.
        """
        await self.inventory.reserve(product_id, quantity)

    async def release(self, product_id: UUID, quantity: int) -> None:
        """Снять резерв; фиксация транзакции остаётся за вызывающим сервисом."""
        await self.inventory.release(product_id, quantity)

    async def commit_sale(self, product_id: UUID, quantity: int) -> None:
        """Перенести количество из резерва в продажи без фиксации транзакции."""
        await self.inventory.commit_sale(product_id, quantity)
