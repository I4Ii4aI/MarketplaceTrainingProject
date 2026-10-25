"""Запросы и создание записей о платежах."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.payments.payment import Payment
from app.domain.payment_status import PaymentStatus


class PaymentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, order_id: UUID, amount, currency: str, external_id: str) -> Payment:
        payment = Payment(
            order_id=order_id,
            amount=amount,
            currency=currency,
            external_id=external_id,
            status=PaymentStatus.PENDING,
        )
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def get_by_external_id(self, external_id: str) -> Payment | None:
        statement = select(Payment).where(Payment.external_id == external_id)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_by_id(self, payment_id: UUID, *, for_update: bool = False) -> Payment | None:
        statement = select(Payment).where(Payment.id == payment_id)
        if for_update:
            statement = statement.with_for_update(of=Payment).execution_options(
                populate_existing=True
            )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_by_order(self, order_id: UUID, *, for_update: bool = False) -> Payment | None:
        statement = (
            select(Payment)
            .where(Payment.order_id == order_id)
            .order_by(Payment.created_at.desc())
        )
        if for_update:
            statement = statement.with_for_update(of=Payment).execution_options(
                populate_existing=True
            )
        return (await self.session.execute(statement)).scalars().first()
