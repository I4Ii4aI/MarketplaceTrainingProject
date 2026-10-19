from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.deps import CurrentUser, DbSession, require_permission
from app.core.permissions import Permission
from app.schemas.cart import CartItemAdd, CartItemUpdate, CartRead
from app.services.cart import (
    CartError,
    CartItemNotFound,
    CartOutOfStock,
    CartProductNotFound,
    CartService,
)

router = APIRouter(
    prefix="/cart",
    tags=["cart"],
    dependencies=[Depends(require_permission(Permission.CART_MANAGE_OWN))],
)


@router.get("", response_model=CartRead)
async def get_cart(current_user: CurrentUser, session: DbSession) -> CartRead:
    cart = await CartService(session).get_or_create_cart(current_user.id)
    return CartRead.model_validate(cart)


@router.post("/items", response_model=CartRead)
async def add_item(
    payload: CartItemAdd,
    current_user: CurrentUser,
    session: DbSession,
) -> CartRead:
    try:
        cart = await CartService(session).add_item(
            current_user.id, payload.product_id, payload.qty
        )
    except CartProductNotFound as exc:
        raise HTTPException(status_code=404, detail="Product not found") from exc
    except CartOutOfStock as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CartError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CartRead.model_validate(cart)


@router.patch("/items/{item_id}", response_model=CartRead)
async def update_item(
    item_id: UUID,
    payload: CartItemUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> CartRead:
    try:
        cart = await CartService(session).update_item(
            current_user.id, item_id, payload.qty
        )
    except CartItemNotFound as exc:
        raise HTTPException(status_code=404, detail="Cart item not found") from exc
    except CartOutOfStock as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CartRead.model_validate(cart)


@router.delete("/items/{item_id}", response_model=CartRead)
async def remove_item(
    item_id: UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> CartRead:
    try:
        cart = await CartService(session).remove_item(current_user.id, item_id)
    except CartItemNotFound as exc:
        raise HTTPException(status_code=404, detail="Cart item not found") from exc
    return CartRead.model_validate(cart)


@router.delete("", response_model=CartRead)
async def clear_cart(current_user: CurrentUser, session: DbSession) -> CartRead:
    cart = await CartService(session).clear_cart(current_user.id)
    return CartRead.model_validate(cart)
