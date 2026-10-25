"""Запросы и изменения категорий каталога."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog import Category


class CategoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, category_id: UUID) -> Category | None:
        statement = select(Category).where(Category.id == category_id)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_by_name(self, name: str) -> Category | None:
        statement = select(Category).where(Category.name == name)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def is_descendant(self, category_id: UUID, ancestor_id: UUID) -> bool:
        """Проверить, является ли категория потомком указанной категории-предка."""
        current_id: UUID | None = category_id
        seen: set[UUID] = set()
        while current_id is not None and current_id not in seen:
            if current_id == ancestor_id:
                return True
            seen.add(current_id)
            current = await self.get(current_id)
            current_id = current.parent_id if current is not None else None
        return False

    async def list_categories(self, only_active: bool = True) -> list[Category]:
        statement = select(Category).order_by(Category.name)
        if only_active:
            statement = statement.where(Category.is_active.is_(True))
        return list((await self.session.execute(statement)).scalars().all())

    async def create(self, name: str, parent_id: UUID | None, is_active: bool) -> Category:
        cat = Category(name=name, parent_id=parent_id, is_active=is_active)
        self.session.add(cat)
        await self.session.flush()
        return cat

    async def delete(self, category: Category) -> None:
        await self.session.delete(category)
        await self.session.flush()
