from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog import Category
from app.repositories.category import CategoryRepository


class CategoryError(Exception):
    pass


class CategoryNotFound(CategoryError):
    pass


class CategoryNameConflict(CategoryError):
    pass


class CategoryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.categories = CategoryRepository(session)

    async def get(self, category_id: UUID) -> Category:
        category = await self.categories.get(category_id)
        if category is None:
            raise CategoryNotFound(category_id)
        return category

    async def create(
        self,
        *,
        name: str,
        parent_id: UUID | None,
        is_active: bool,
    ) -> Category:
        if await self.categories.get_by_name(name) is not None:
            raise CategoryNameConflict(name)

        if parent_id is not None:
            parent = await self.categories.get(parent_id)
            if parent is None:
                raise CategoryNotFound(parent_id)

        try:
            category = await self.categories.create(name, parent_id, is_active)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if await self.categories.get_by_name(name) is not None:
                raise CategoryNameConflict(name) from exc
            raise

        return category

    async def update(
        self,
        category_id: UUID,
        *,
        name: str | None = None,
        parent_id: UUID | None = None,
        update_parent: bool = False,
        is_active: bool | None = None,
    ) -> Category:
        category = await self.categories.get(category_id)
        if category is None:
            raise CategoryNotFound(category_id)

        if name is not None and name != category.name:
            existing = await self.categories.get_by_name(name)
            if existing is not None:
                raise CategoryNameConflict(name)
            category.name = name

        if update_parent and parent_id is None:
            category.parent_id = None
        elif parent_id is not None:
            if parent_id == category.id:
                raise CategoryError("Category cannot be its own parent")
            parent = await self.categories.get(parent_id)
            if parent is None:
                raise CategoryNotFound(parent_id)
            if await self.categories.is_descendant(parent.id, category.id):
                raise CategoryError("Category cannot be moved below one of its descendants")
            category.parent_id = parent_id

        if is_active is not None:
            category.is_active = is_active

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if name is not None and await self.categories.get_by_name(name) is not None:
                raise CategoryNameConflict(name) from exc
            raise
        return category
