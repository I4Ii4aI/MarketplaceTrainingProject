from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.deps import CurrentUser, DbSession, require_permission
from app.core.permissions import Permission
from app.schemas.payment import PaymentRead
from app.services.payment import (
    PaymentNotAllowed,
    PaymentOrderNotFound,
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
    try:
        payment = await PaymentService(session).initiate_payment(order_id, current_user.id)
    except PaymentOrderNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PaymentNotAllowed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return PaymentRead.model_validate(payment)
