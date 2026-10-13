from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import AsyncSessionLocal


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session

#пример функции с Depends
# from typing import Annotated
#
# from fastapi import Depends
# from sqlalchemy.ext.asyncio import AsyncSession
#
# from dependencies.dependency import get_db
#
# DbSession = Annotated[AsyncSession, Depends(get_db)]
#
#
# @router.get("/wallets/balance")
# async def def_balance(
#     db: DbSession,
#     wallet_name: str | None = None,
# ):