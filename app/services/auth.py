"""Бизнес-операции регистрации пользователя и проверки его учётных данных."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authentication_security import hash_password_async, verify_password_async
from app.db.models.user import User
from app.repositories.user import UserRepository


class AuthError(Exception):
    """Базовая ошибка сценариев регистрации и аутентификации."""


class EmailAlreadyExistsError(AuthError):
    pass


class InvalidCredentialsError(AuthError):
    pass


class RoleNotFoundError(AuthError):
    pass


class AuthService:
    """Выполняет сценарии регистрации и входа пользователей."""
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)

    async def register(
        self,
        email: str,
        password: str,
        first_name: str,
        last_name: str,
    ) -> User:
        """Создать активного покупателя и назначить ему роль по умолчанию."""
        if await self.users.get_by_email(email) is not None:
            raise EmailAlreadyExistsError(email)

        role = await self.users.get_role_by_name("customer")
        if role is None:
            raise RoleNotFoundError("Role 'customer' is missing")

        try:
            # Пароль хешируется до записи, а назначение базовой роли входит в ту
            # же транзакцию: аккаунт не может появиться без требуемой роли.
            user = await self.users.create(
                email=email,
                password_hash=await hash_password_async(password),
                first_name=first_name,
                last_name=last_name,
            )
            await self.users.assign_role(user, role)
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            # Предварительная проверка email не защищает от параллельной
            # регистрации; окончательное решение принимает уникальное ограничение БД.
            if await self.users.get_by_email(email) is not None:
                raise EmailAlreadyExistsError(email) from error
            raise

        registered_user = await self.users.get_by_id(user.id)
        if registered_user is None:
            raise RuntimeError("Registered user could not be reloaded")
        return registered_user

    async def authenticate(self, email: str, password: str) -> User:
        """Проверить пароль и активность пользователя перед выдачей токена."""
        user = await self.users.get_by_email(email)
        if user is None or not await verify_password_async(password, user.password_hash):
            raise InvalidCredentialsError()
        if not user.is_active:
            raise InvalidCredentialsError()
        return user
