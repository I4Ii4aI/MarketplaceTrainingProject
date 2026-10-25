"""Хранение событий от платёжного провайдера и защита от повторной обработки."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.payments.webhook import Webhook


class WebhookRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_external_id(self, provider: str, external_id: str) -> Webhook | None:
        statement = select(Webhook).where(
            Webhook.provider == provider,
            Webhook.external_id == external_id,
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def create(self, provider: str, external_id: str, payload: dict) -> Webhook:
        event = Webhook(
            provider=provider,
            external_id=external_id,
            payload=payload,
        )
        self.session.add(event)
        await self.session.flush()
        return event