"""Запросы и изменения товаров каталога."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.catalog import Product


class ProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(
        self,
        product_id: UUID,
        *,
        load_inventory: bool = True,
    ) -> Product | None:
        statement = select(Product).where(Product.id == product_id)
        if load_inventory:
            statement = statement.options(selectinload(Product.inventory))
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_by_ids(
        self,
        product_ids: list[UUID],
        *,
        load_inventory: bool = True,
    ) -> list[Product]:
        """Загрузить товары одним запросом для корзины или оформления заказа."""
        if not product_ids:
            return []
        statement = select(Product).where(Product.id.in_(product_ids))
        if load_inventory:
            statement = statement.options(selectinload(Product.inventory))
        return list((await self.session.execute(statement)).scalars().all())

    async def list_products(
        self,
        *,
        only_active: bool = True,
        category_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Product], int]:
        filters = []
        if only_active:
            filters.append(Product.is_active.is_(True))
        if category_id is not None:
            # TODO: включить дочерние категории, если фильтр будет обходить всё дерево.
            filters.append(Product.category_id == category_id)

        count_stmt = select(func.count(Product.id)).where(*filters)
        total = (await self.session.execute(count_stmt)).scalar_one()

        statement = (
            select(Product)
            .where(*filters)
            .options(selectinload(Product.inventory))
            .order_by(Product.name)
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(statement)).scalars().all())
        return items, total

    async def create(
        self,
        name: str,
        description: str | None,
        price: Decimal,
        currency: str,
        category_id: UUID,
        is_active: bool,
    ) -> Product:
        product = Product(
            name=name,
            description=description,
            price=price,
            currency=currency,
            category_id=category_id,
            is_active=is_active,
        )
        self.session.add(product)
        await self.session.flush()
        return product

    async def delete(self, product: Product) -> None:
        await self.session.delete(product)
        await self.session.flush()
