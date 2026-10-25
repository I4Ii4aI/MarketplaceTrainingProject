"""Запросы и создание пользователей, ролей и связей между ними."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.rbac import Role
from app.db.models.user import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_email(self, email: str) -> User | None:
        statement = (
            select(User)
            .where(User.email == email)
            .options(selectinload(User.roles).selectinload(Role.permissions))
        )
        return (await self.session.execute(statement)).scalar_one_or_none()


    async def get_by_id(self, user_id: UUID) -> User | None:
        statement = (
            select(User)
            .where(User.id == user_id)
            .options(selectinload(User.roles).selectinload(Role.permissions))
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_role_by_name(self, name: str) -> Role | None:
        statement = select(Role).where(Role.name == name)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def create(
            self,
            email: str,
            password_hash: str,
            first_name: str,
            last_name: str,
    ) -> User:
        user = User(
            email=email,
            password_hash=password_hash,
            first_name=first_name,
            last_name=last_name,
            is_active=True,
            roles=[],
        )
        self.session.add(user)
        await self.session.flush()
        return user


    async def assign_role(self, user: User, role: Role) -> None:
        user.roles.append(role)
        await self.session.flush()
