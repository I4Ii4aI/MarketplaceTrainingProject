"""HTTP-маршруты регистрации, входа, обновления токенов и получения профиля."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError

from app.api.v1.api_dependencies import CurrentUser, DbSession
from app.core.authentication_security import (
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.repositories.user import UserRepository
from app.schemas.token import RefreshRequest, Token
from app.schemas.user import UserCreate, UserRead, UserWithPermissions
from app.services.auth import (
    AuthService,
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    RoleNotFoundError,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def register(payload: UserCreate, session: DbSession) -> UserRead:
    """Зарегистрировать покупателя с ролью по умолчанию."""
    try:
        user = await AuthService(session).register(
            email=payload.email,
            password=payload.password,
            first_name=payload.first_name,
            last_name=payload.last_name,
        )
    except EmailAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from error
    except RoleNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Default role is not configured",
        ) from error

    return UserRead.model_validate(user)


@router.post("/login", response_model=Token)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: DbSession,
) -> Token:
    """Проверить учётные данные и выдать токены доступа и обновления."""
    try:
        user = await AuthService(session).authenticate(
            email=form.username,
            password=form.password,
        )
    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    subject = str(user.id)
    return Token(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
    )


@router.post("/refresh", response_model=Token)
async def refresh(payload: RefreshRequest, session: DbSession) -> Token:
    """Проверить токен обновления и выдать новую пару токенов."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        token_payload = decode_token(payload.refresh_token)
        if token_payload.get("type") != "refresh":
            raise credentials_exc
        subject = token_payload.get("sub")
        user_id = UUID(subject)
    except (JWTError, TypeError, ValueError) as error:
        raise credentials_exc from error

    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise credentials_exc

    subject_str = str(user.id)
    return Token(
        access_token=create_access_token(subject_str),
        refresh_token=create_refresh_token(subject_str),
    )


@router.get("/me", response_model=UserWithPermissions)
async def me(current_user: CurrentUser) -> UserWithPermissions:
    """Вернуть профиль текущего пользователя вместе с его разрешениями."""
    permissions = sorted(
        {permission.code for role in current_user.roles for permission in role.permissions}
    )
    user_data = UserRead.model_validate(current_user).model_dump()
    return UserWithPermissions(**user_data, permissions=permissions)
