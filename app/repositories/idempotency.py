"""Хранение ключей идемпотентности и сохранённых ответов."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.idempotency import IdempotencyKey


class IdempotencyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: UUID, key: str) -> IdempotencyKey | None:
        statement = select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.key == key,
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def save(
        self,
        user_id: UUID,
        key: str,
        response_body: dict[str, Any],
    ) -> IdempotencyKey:
        record = IdempotencyKey(
            user_id=user_id,
            key=key,
            response_body=response_body,
        )
        self.session.add(record)
        await self.session.flush()
        return record
