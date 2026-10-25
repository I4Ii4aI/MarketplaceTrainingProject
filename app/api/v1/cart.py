"""HTTP-маршруты чтения и изменения корзины покупателя."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.api_dependencies import CurrentUser, DbSession, require_permission
from app.core.permissions import Permission
from app.schemas.cart import CartItemAdd, CartItemUpdate, CartRead
from app.services.cart import (
    CartError,
    CartItemNotFoundError,
    CartOutOfStockError,
    CartProductNotFoundError,
    CartService,
)

router = APIRouter(
    prefix="/cart",
    tags=["cart"],
    dependencies=[Depends(require_permission(Permission.CART_MANAGE_OWN))],
)


@router.get("", response_model=CartRead)
async def get_cart(current_user: CurrentUser, session: DbSession) -> CartRead:
    """Вернуть корзину текущего пользователя, создав её при первом обращении."""
    cart = await CartService(session).get_or_create_cart(current_user.id)
    return CartRead.model_validate(cart)


@router.post("/items", response_model=CartRead)
async def add_item(
    payload: CartItemAdd,
    current_user: CurrentUser,
    session: DbSession,
) -> CartRead:
    """Добавить товар в корзину с проверкой доступного остатка."""
    try:
        cart = await CartService(session).add_item(
            current_user.id, payload.product_id, payload.qty
        )
    except CartProductNotFoundError as error:
        raise HTTPException(status_code=404, detail="Product not found") from error
    except CartOutOfStockError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except CartError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return CartRead.model_validate(cart)


@router.patch("/items/{item_id}", response_model=CartRead)
async def update_item(
    item_id: UUID,
    payload: CartItemUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> CartRead:
    """Изменить количество товара в корзине."""
    try:
        cart = await CartService(session).update_item(
            current_user.id, item_id, payload.qty
        )
    except CartItemNotFoundError as error:
        raise HTTPException(status_code=404, detail="Cart item not found") from error
    except CartOutOfStockError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return CartRead.model_validate(cart)


@router.delete("/items/{item_id}", response_model=CartRead)
async def remove_item(
    item_id: UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> CartRead:
    """Удалить одну товарную позицию из корзины."""
    try:
        cart = await CartService(session).remove_item(current_user.id, item_id)
    except CartItemNotFoundError as error:
        raise HTTPException(status_code=404, detail="Cart item not found") from error
    return CartRead.model_validate(cart)


@router.delete("", response_model=CartRead)
async def clear_cart(current_user: CurrentUser, session: DbSession) -> CartRead:
    """Удалить все товарные позиции из корзины текущего пользователя."""
    cart = await CartService(session).clear_cart(current_user.id)
    return CartRead.model_validate(cart)
