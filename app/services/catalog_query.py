"""Запросы активных категорий и товаров для публичного каталога."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog import Category, Product
from app.repositories.category import CategoryRepository
from app.repositories.product import ProductRepository


class CatalogQueryService:
    """
    Сервис чтения публичного каталога.

    Возвращает только активные категории и товары; изменения данных выполняют
    сервисы каталога и административные маршруты.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.categories = CategoryRepository(session)
        self.products = ProductRepository(session)

    async def list_active_categories(self) -> list[Category]:
        """Вернуть активные категории для публичного каталога."""
        return await self.categories.list_categories(only_active=True)

    async def list_active_products(
        self,
        *,
        category_id: UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Product], int]:
        """Вернуть страницу активных товаров и общее количество результатов."""
        return await self.products.list_products(
            only_active=True,
            category_id=category_id,
            limit=limit,
            offset=offset,
        )

    async def get_active_product(self, product_id: UUID) -> Product | None:
        """Вернуть товар, если он существует и активен."""
        product = await self.products.get(product_id)
        if product is None or not product.is_active:
            return None
        return product
