"""Атомарные операции с остатками, резервами и продажами на складе."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog.inventory import Inventory


class InventoryOutOfStockError(Exception):
    def __init__(self, product_id: UUID, requested: int) -> None:
        super().__init__(f"Product {product_id}: not enough stock (requested {requested})")
        self.product_id = product_id
        self.requested = requested


class InventoryOperationError(Exception):
    """Операция невозможна из-за несогласованного резерва или складского остатка."""


class InventoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, product_id: UUID) -> Inventory | None:
        statement = select(Inventory).where(Inventory.product_id == product_id)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def create(self, product_id: UUID, total_quantity: int) -> Inventory:
        inventory = Inventory(product_id=product_id, total_qty=total_quantity)
        self.session.add(inventory)
        await self.session.flush()
        return inventory

    async def reserve(self, product_id: UUID, quantity: int) -> None:
        """Атомарно резервирует количество товара, если остатка достаточно."""
        if quantity <= 0:
            raise ValueError("qty must be positive")

        # Условие и увеличение счётчика выполняются одним UPDATE в БД. Это не
        # позволяет двум checkout одновременно зарезервировать один остаток.
        statement = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.total_qty - Inventory.reserved_qty - Inventory.sold_qty >= quantity,
            )
            .values(reserved_qty=Inventory.reserved_qty + quantity)
        )
        result = await self.session.execute(statement)
        if result.rowcount != 1:
            raise InventoryOutOfStockError(product_id, quantity)

    async def release(self, product_id: UUID, quantity: int) -> None:
        """Атомарно снимает резерв (например, при отмене заказа)."""
        if quantity <= 0:
            raise ValueError("qty must be positive")

        statement = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.reserved_qty >= quantity,
            )
            .values(reserved_qty=Inventory.reserved_qty - quantity)
        )
        result = await self.session.execute(statement)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot release {quantity} (reserved is less)"
            )

    async def commit_sale(self, product_id: UUID, quantity: int) -> None:
        """Перенести количество из резерва в продажи после подтверждения оплаты."""
        if quantity <= 0:
            raise ValueError("qty must be positive")

        # total_qty отражает учтённый запас, а sold_qty — его проданную часть;
        # товар становится снова доступен только после явного возврата в остаток.
        statement = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.reserved_qty >= quantity,
            )
            .values(
                reserved_qty=Inventory.reserved_qty - quantity,
                sold_qty=Inventory.sold_qty + quantity,
            )
        )
        result = await self.session.execute(statement)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot commit sale of {quantity} " f"(reserved is less)"
            )

    async def refund_sale(self, product_id: UUID, quantity: int) -> None:
        """Возвращает проданное количество в доступный остаток после приёмки товара."""
        if quantity <= 0:
            raise ValueError("qty must be positive")

        # Уменьшаем sold_qty, сохраняя total_qty: возвращённые единицы снова
        # входят в доступный остаток, вычисляемый из трёх складских счётчиков.
        statement = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.sold_qty >= quantity,
            )
            .values(sold_qty=Inventory.sold_qty - quantity)
        )
        result = await self.session.execute(statement)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot refund sale of {quantity} "
                "(sold quantity is less)"
            )

    async def adjust(self, product_id: UUID, quantity_change: int) -> Inventory:
        """Изменить общее количество с блокировкой строки и проверкой складского остатка."""
        # Блокировка нужна, чтобы корректировка не затёрла параллельный резерв
        # или продажу, выполненные между чтением остатка и его записью.
        statement = select(Inventory).where(Inventory.product_id == product_id).with_for_update()
        inventory = (await self.session.execute(statement)).scalar_one_or_none()
        if inventory is None:
            raise InventoryOperationError(f"Product {product_id}: inventory not found")

        new_total_quantity = inventory.total_qty + quantity_change
        # Нельзя уменьшить общий запас ниже уже зарезервированного и проданного.
        if new_total_quantity < inventory.reserved_qty + inventory.sold_qty:
            raise InventoryOperationError(
                f"Product {product_id}: cannot set total to {new_total_quantity}, "
                f"reserved+sold is {inventory.reserved_qty + inventory.sold_qty}"
            )
        inventory.total_qty = new_total_quantity
        await self.session.flush()
        return inventory

    async def get_many(self, product_ids: list[UUID]) -> dict[UUID, Inventory]:
        """Загрузить складские записи и вернуть словарь по идентификаторам товаров."""
        if not product_ids:
            return {}
        statement = select(Inventory).where(Inventory.product_id.in_(product_ids))
        rows = (await self.session.execute(statement)).scalars().all()
        return {inventory.product_id: inventory for inventory in rows}


    async def restock(self, product_id: UUID, quantity: int) -> None:
        """Возвращает принятое на склад количество из продаж в доступный остаток."""
        if quantity <= 0:
            raise ValueError("qty must be positive")

        statement = (
            update(Inventory)
            .where(
                Inventory.product_id == product_id,
                Inventory.sold_qty >= quantity,
            )
            .values(sold_qty=Inventory.sold_qty - quantity)
        )
        result = await self.session.execute(statement)
        if result.rowcount != 1:
            raise InventoryOperationError(
                f"Product {product_id}: cannot restock {quantity} (sold is less)"
            )
