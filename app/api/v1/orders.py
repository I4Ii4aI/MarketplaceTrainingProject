"""HTTP-маршруты оформления, чтения и отмены заказов."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.api.v1.api_dependencies import CurrentUser, DbSession, require_permission
from app.core.permissions import Permission
from app.domain.order_status import InvalidOrderTransitionError
from app.schemas.checkout import CheckoutRequest
from app.schemas.order import OrderRead
from app.services.checkout import (
    CheckoutCurrencyMismatchError,
    CheckoutError,
    CheckoutOutOfStockError,
    CheckoutProductUnavailableError,
    CheckoutService,
    EmptyCartError,
)
from app.services.order import OrderInventoryError, OrderNotFoundError, OrderService

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post(
    "/checkout",
    response_model=OrderRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(Permission.ORDER_CREATE))],
)
async def checkout(
    current_user: CurrentUser,
    session: DbSession,
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=255),
    ],
    payload: CheckoutRequest | None = None,
) -> OrderRead:
    """Создать заказ, зарезервировать товар и применить промокод при наличии."""
    try:
        order, _ = await CheckoutService(session).checkout(
            current_user.id,
            idempotency_key,
            promo_code=payload.promo_code if payload else None,
        )
    except EmptyCartError as error:
        raise HTTPException(status_code=400, detail="Cart is empty") from error
    except (CheckoutOutOfStockError, CheckoutProductUnavailableError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except CheckoutCurrencyMismatchError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except CheckoutError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    return OrderRead.model_validate(order)


@router.get(
    "",
    response_model=list[OrderRead],
    dependencies=[Depends(require_permission(Permission.ORDER_READ_OWN))],
)
async def list_orders(current_user: CurrentUser, session: DbSession) -> list[OrderRead]:
    """Вернуть заказы текущего пользователя."""
    orders = await OrderService(session).list_user_orders(current_user.id)
    return [OrderRead.model_validate(order) for order in orders]


@router.get(
    "/{order_id}",
    response_model=OrderRead,
    dependencies=[Depends(require_permission(Permission.ORDER_READ_OWN))],
)
async def get_order(
    order_id: UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> OrderRead:
    """Вернуть заказ, принадлежащий текущему пользователю."""
    try:
        order = await OrderService(session).get_order(order_id, current_user.id)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="Order not found") from error
    return OrderRead.model_validate(order)


@router.post(
    "/{order_id}/cancel",
    response_model=OrderRead,
    dependencies=[Depends(require_permission(Permission.ORDER_CANCEL_OWN))],
)
async def cancel_own_order(
    order_id: UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> OrderRead:
    """Отменить неоплаченный заказ текущего пользователя."""
    try:
        order = await OrderService(session).cancel_own_order(order_id, current_user.id)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="Order not found") from error
    except OrderInventoryError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except InvalidOrderTransitionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return OrderRead.model_validate(order)
