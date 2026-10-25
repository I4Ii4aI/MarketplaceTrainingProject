"""Бизнес-правила создания, изменения и удаления товаров."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog import Product
from app.repositories.category import CategoryRepository
from app.repositories.inventory import InventoryRepository
from app.repositories.product import ProductRepository
from app.services.category import CategoryNotFoundError


class ProductError(Exception):
    pass


class ProductNotFoundError(ProductError):
    pass


class ProductService:
    """Проверяет ограничения каталога при создании и изменении товара."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.products = ProductRepository(session)
        self.categories = CategoryRepository(session)
        self.inventory = InventoryRepository(session)

    async def get(self, product_id: UUID) -> Product:
        """Вернуть товар или сообщить, что он отсутствует."""
        product = await self.products.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)
        return product

    async def create(
        self,
        *,
        name: str,
        description: str | None,
        price: Decimal,
        currency: str,
        category_id: UUID,
        is_active: bool,
        initial_stock: int,
    ) -> Product:
        """Создать товар, проверить категорию и при необходимости завести остаток."""
        # Проверяем, что категория существует — до создания товара.
        category = await self.categories.get(category_id)
        if category is None:
            raise CategoryNotFoundError(category_id)

        try:
            product = await self.products.create(
                name=name,
                description=description,
                price=price,
                currency=currency,
                category_id=category_id,
                is_active=is_active,
            )
            await self.inventory.create(product.id, total_quantity=initial_stock)
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            raise ProductError(str(error)) from error

        reloaded = await self.products.get(product.id)
        if reloaded is None:
            raise RuntimeError("Product disappeared after commit")
        return reloaded

    async def update(
        self,
        product_id: UUID,
        *,
        name: str | None = None,
        description: str | None = None,
        update_description: bool = False,
        price: Decimal | None = None,
        currency: str | None = None,
        category_id: UUID | None = None,
        is_active: bool | None = None,
    ) -> Product:
        """Изменить переданные поля товара и проверить новую категорию."""
        product = await self.products.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)

        if category_id is not None and category_id != product.category_id:
            category = await self.categories.get(category_id)
            if category is None:
                raise CategoryNotFoundError(category_id)
            product.category_id = category_id

        if name is not None:
            product.name = name
        if update_description:
            product.description = description
        if price is not None:
            product.price = price
        if currency is not None:
            product.currency = currency
        if is_active is not None:
            product.is_active = is_active

        await self.session.commit()
        return product

    async def soft_delete(self, product_id: UUID) -> Product:
        """Мягкое удаление: скрывает товар из публичного каталога, не ломая историю."""
        product = await self.products.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)
        product.is_active = False
        await self.session.commit()
        return product
