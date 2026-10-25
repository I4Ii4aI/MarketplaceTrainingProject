"""Запросы и создание возвратов средств."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Refund
from app.domain.refund_status import RefundStatus


class RefundRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, refund_id: UUID, *, for_update: bool = False) -> Refund | None:
        statement = select(Refund).where(Refund.id == refund_id)
        if for_update:
            statement = statement.with_for_update(of=Refund).execution_options(
                populate_existing=True
            )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_by_external_id(
        self, external_id: str, *, for_update: bool = False
    ) -> Refund | None:
        statement = select(Refund).where(Refund.external_id == external_id)
        if for_update:
            statement = statement.with_for_update(of=Refund).execution_options(
                populate_existing=True
            )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def create(
        self, payment_id: UUID, amount: Decimal, reason: str, status: RefundStatus
    ) -> Refund:
        refund = Refund(payment_id=payment_id, amount=amount, reason=reason, status=status)
        self.session.add(refund)
        await self.session.flush()
        return refund

    async def get_reserved_amount(self, payment_id: UUID) -> Decimal:
        """Суммировать завершённые и выполняющиеся возвраты для защиты от переплаты."""
        statement = select(func.sum(Refund.amount)).where(
            Refund.payment_id == payment_id,
            Refund.status.in_(
                [
                    RefundStatus.REQUESTED,
                    RefundStatus.PROCESSING,
                    RefundStatus.SUCCEEDED,
                ]
            ),
        )
        result = (await self.session.execute(statement)).scalar()
        return result or Decimal("0.00")

    async def get_total_succeeded(self, payment_id: UUID) -> Decimal:
        statement = select(func.sum(Refund.amount)).where(
            Refund.payment_id == payment_id,
            Refund.status == RefundStatus.SUCCEEDED,
        )
        result = (await self.session.execute(statement)).scalar()
        return result or Decimal("0.00")
