"""Поиск промокодов и атомарный учёт их использований."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.promo import PromoCode


class PromoCodeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_code(self, code: str) -> PromoCode | None:
        statement = select(PromoCode).where(PromoCode.code == code.strip().upper())
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def apply_promo_code(self, code: str) -> PromoCode | None:
        """
        Проверить активность, срок и лимит, одновременно заняв одно использование.

        Одно условное обновление защищает ограниченный промокод от превышения
        лимита при параллельном оформлении заказов.
        """
        now = datetime.now(UTC)

        statement = (
            update(PromoCode)
            .where(
                PromoCode.code == code.strip().upper(),
                PromoCode.is_active.is_(True),
                or_(PromoCode.valid_from.is_(None), PromoCode.valid_from <= now),
                or_(PromoCode.valid_to.is_(None), PromoCode.valid_to >= now),
                or_(PromoCode.max_uses.is_(None), PromoCode.used_count < PromoCode.max_uses),
            )
            .values(used_count=PromoCode.used_count + 1)
            .returning(PromoCode)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def release_use(self, promo_code_id: UUID) -> None:
        """Освободить использование промокода при отмене неоплаченного заказа."""
        statement = (
            update(PromoCode)
            .where(PromoCode.id == promo_code_id, PromoCode.used_count > 0)
            .values(used_count=PromoCode.used_count - 1)
        )
        await self.session.execute(statement)
