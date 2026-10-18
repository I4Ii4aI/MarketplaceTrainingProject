from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog import Category, Product
from app.repositories.category import CategoryRepository
from app.repositories.product import ProductRepository


class CatalogQueryService:
    """
    Read-only сервис для публичного каталога.
    Не содержит бизнес-правил — только читает данные и фильтрует по is_active.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.categories = CategoryRepository(session)
        self.products = ProductRepository(session)

    async def list_active_categories(self) -> list[Category]:
        return await self.categories.list(only_active=True)

    async def list_active_products(
        self,
        *,
        category_id: UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Product], int]:
        return await self.products.list(
            only_active=True,
            category_id=category_id,
            limit=limit,
            offset=offset,
        )

    async def get_active_product(self, product_id: UUID) -> Product | None:
        product = await self.products.get(product_id)
        if product is None or not product.is_active:
            return None
        return product