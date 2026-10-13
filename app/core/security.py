import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from jose import jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
TokenType = Literal["access", "refresh"]
_password_semaphore = asyncio.Semaphore(4) #TODO: подумать над значениями
                                           # (пока что будет такой костыль)

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

async def hash_password_async(password: str) -> str:
    async with _password_semaphore:
        return await asyncio.to_thread(
            hash_password,
            password,
        )


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)

async def verify_password_async(
    password: str,
    password_hash: str,
) -> bool:
    async with _password_semaphore:
        return await asyncio.to_thread(
            verify_password,
            password,
            password_hash,
        )


def _create_token(
    subject: str,
    token_type: TokenType,
    expires_delta: timedelta,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_access_token(subject: str) -> str:
    return _create_token(
        subject,
        "access",
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(subject: str) -> str:
    return _create_token(
        subject,
        "refresh",
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(
        token,
        settings.JWT_SECRET,
        algorithms=[settings.JWT_ALGORITHM],
    )
