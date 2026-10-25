"""Зависимости HTTP-маршрутов для сессии БД, текущего пользователя и проверки разрешений."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authentication_security import decode_token
from app.core.permissions import Permission
from app.db.database_session import get_db
from app.db.models.user import User
from app.repositories.user import UserRepository

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: DbSession,
) -> User:
    """Проверить токен доступа и загрузить активного пользователя."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise credentials_exception
        subject = payload.get("sub")
        user_id = UUID(subject)
    except (JWTError, TypeError, ValueError) as error:
        raise credentials_exception from error

    user = await UserRepository(session).get_by_id(user_id)
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def _collect_permissions(user: User) -> set[str]:
    return {permission.code for role in user.roles for permission in role.permissions}


def require_permission(*required: Permission):
    """Создать зависимость, проверяющую наличие всех указанных разрешений."""
    async def permission_checker(current_user: CurrentUser) -> User:
        missing = {permission.value for permission in required} - _collect_permissions(current_user)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permissions: {sorted(missing)}",
            )
        return current_user

    return permission_checker
