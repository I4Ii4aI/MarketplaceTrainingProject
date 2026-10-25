"""Бизнес-правила создания, изменения и удаления категорий."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.catalog import Category
from app.repositories.category import CategoryRepository


class CategoryError(Exception):
    pass


class CategoryNotFoundError(CategoryError):
    pass


class CategoryNameConflictError(CategoryError):
    pass


class CategoryService:
    """Проверяет бизнес-ограничения при создании и изменении категорий."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.categories = CategoryRepository(session)

    async def get(self, category_id: UUID) -> Category:
        """Вернуть категорию или выбросить ошибку, если она отсутствует."""
        category = await self.categories.get(category_id)
        if category is None:
            raise CategoryNotFoundError(category_id)
        return category

    async def create(
        self,
        *,
        name: str,
        parent_id: UUID | None,
        is_active: bool,
    ) -> Category:
        """Создать категорию после проверки родителя и уникальности имени."""
        if await self.categories.get_by_name(name) is not None:
            raise CategoryNameConflictError(name)

        if parent_id is not None:
            parent = await self.categories.get(parent_id)
            if parent is None:
                raise CategoryNotFoundError(parent_id)

        try:
            category = await self.categories.create(name, parent_id, is_active)
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            if await self.categories.get_by_name(name) is not None:
                raise CategoryNameConflictError(name) from error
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
        """Обновить категорию и проверить допустимость новой иерархии."""
        category = await self.categories.get(category_id)
        if category is None:
            raise CategoryNotFoundError(category_id)

        if name is not None and name != category.name:
            existing = await self.categories.get_by_name(name)
            if existing is not None:
                raise CategoryNameConflictError(name)
            category.name = name

        if update_parent and parent_id is None:
            category.parent_id = None
        elif parent_id is not None:
            if parent_id == category.id:
                raise CategoryError("Category cannot be its own parent")
            parent = await self.categories.get(parent_id)
            if parent is None:
                raise CategoryNotFoundError(parent_id)
            if await self.categories.is_descendant(parent.id, category.id):
                raise CategoryError("Category cannot be moved below one of its descendants")
            category.parent_id = parent_id

        if is_active is not None:
            category.is_active = is_active

        try:
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            if name is not None and await self.categories.get_by_name(name) is not None:
                raise CategoryNameConflictError(name) from error
            raise
        return category
