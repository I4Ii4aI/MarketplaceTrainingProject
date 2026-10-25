"""HTTP-маршруты подачи и согласования возвратов средств."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.api_dependencies import CurrentUser, DbSession, require_permission
from app.core.permissions import Permission
from app.schemas.refund import RefundCreate, RefundRead
from app.services.refund import RefundError, RefundService

router = APIRouter(prefix="/refunds", tags=["refunds"])


@router.post(
    "/orders/{order_id}",
    response_model=RefundRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(Permission.REFUND_REQUEST))],
)
async def request_refund(
    order_id: UUID,
    payload: RefundCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> RefundRead:
    """Подать запрос на полный или частичный возврат средств."""
    try:
        refund = await RefundService(session).request_refund(
            order_id, current_user.id, payload.amount, payload.reason
        )
    except RefundError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return RefundRead.model_validate(refund)


@router.post(
    "/{refund_id}/approve",
    response_model=RefundRead,
    dependencies=[Depends(require_permission(Permission.REFUND_APPROVE))],
)
async def approve_refund(
    refund_id: UUID,
    session: DbSession,
) -> RefundRead:
    """Согласовать возврат и передать его платёжному провайдеру."""
    try:
        refund = await RefundService(session).approve_refund(refund_id)
    except RefundError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return RefundRead.model_validate(refund)
