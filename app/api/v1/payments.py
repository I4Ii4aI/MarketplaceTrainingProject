"""HTTP-маршруты создания платежей по заказам."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.api_dependencies import CurrentUser, DbSession, require_permission
from app.core.permissions import Permission
from app.schemas.payment import PaymentRead
from app.services.payment import (
    PaymentNotAllowedError,
    PaymentOrderNotFoundError,
    PaymentService,
)

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post(
    "/orders/{order_id}",
    response_model=PaymentRead,
    dependencies=[Depends(require_permission(Permission.PAYMENT_CREATE))],
)
async def initiate_payment(
    order_id: UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> PaymentRead:
    """Создать платёж для доступного к оплате заказа."""
    try:
        payment = await PaymentService(session).initiate_payment(order_id, current_user.id)
    except PaymentOrderNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except PaymentNotAllowedError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return PaymentRead.model_validate(payment)
