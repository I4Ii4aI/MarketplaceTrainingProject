from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password_async, verify_password_async
from app.db.models.User import User
from app.repositories.user import UserRepository


class AuthError(Exception):
    """Базовая ошибка сценариев регистрации и аутентификации."""


class EmailAlreadyExists(AuthError):
    pass


class InvalidCredentials(AuthError):
    pass


class RoleNotFound(AuthError):
    pass


class AuthService:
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
        if await self.users.get_by_email(email) is not None:
            raise EmailAlreadyExists(email)

        role = await self.users.get_role_by_name("customer")
        if role is None:
            raise RoleNotFound("Role 'customer' is missing")

        try:
            user = await self.users.create(
                email=email,
                password_hash=await hash_password_async(password),
                first_name=first_name,
                last_name=last_name,
            )
            await self.users.assign_role(user, role)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if await self.users.get_by_email(email) is not None:
                raise EmailAlreadyExists(email) from exc
            raise

        registered_user = await self.users.get_by_id(user.id)
        if registered_user is None:
            raise RuntimeError("Registered user could not be reloaded")
        return registered_user

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.users.get_by_email(email)
        if user is None or not await verify_password_async(
            password, user.password_hash
        ):  # TODO: думай. семафоры.
            raise InvalidCredentials()
        if not user.is_active:
            raise InvalidCredentials()
        return user
