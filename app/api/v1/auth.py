from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError

from app.api.v1.deps import CurrentUser, DbSession
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.repositories.user import UserRepository
from app.schemas.token import RefreshRequest, Token
from app.schemas.user import UserCreate, UserRead, UserWithPermissions
from app.services.auth import (
    AuthService,
    EmailAlreadyExists,
    InvalidCredentials,
    RoleNotFound,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def register(payload: UserCreate, session: DbSession) -> UserRead:
    try:
        user = await AuthService(session).register(
            email=payload.email,
            password=payload.password,
            first_name=payload.first_name,
            last_name=payload.last_name,
        )
    except EmailAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from exc
    except RoleNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Default role is not configured",
        ) from exc

    return UserRead.model_validate(user)


@router.post("/login", response_model=Token)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: DbSession,
) -> Token:
    try:
        user = await AuthService(session).authenticate(
            email=form.username,
            password=form.password,
        )
    except InvalidCredentials as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    subject = str(user.id)
    return Token(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
    )


@router.post("/refresh", response_model=Token)
async def refresh(payload: RefreshRequest, session: DbSession) -> Token:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "refresh":
            raise credentials_exc
        subject = data.get("sub")
        user_id = UUID(subject)
    except (JWTError, TypeError, ValueError) as exc:
        raise credentials_exc from exc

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
    permissions = sorted(
        {perm.code for role in current_user.roles for perm in role.permissions}
    )
    base = UserRead.model_validate(current_user).model_dump()
    return UserWithPermissions(**base, permissions=permissions)
