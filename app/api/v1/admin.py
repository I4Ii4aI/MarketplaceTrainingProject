"""HTTP-маршруты административного управления пользователями, каталогом, складом,
заказами и промокодами.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.v1.api_dependencies import DbSession, require_permission
from app.core.permissions import Permission
from app.db.models.promo import PromoCode
from app.db.models.user import User
from app.domain.order_status import InvalidOrderTransitionError
from app.repositories.inventory import InventoryOperationError
from app.schemas.category import CategoryCreate, CategoryRead, CategoryUpdate
from app.schemas.order import OrderRead, OrderStatusUpdate
from app.schemas.product import (
    InventoryAdjustRequest,
    InventoryRead,
    ProductCreate,
    ProductUpdate,
    ProductWithStock,
)
from app.schemas.promo import PromoCodeCreate
from app.schemas.user import UserRead
from app.services.category import (
    CategoryError,
    CategoryNameConflictError,
    CategoryNotFoundError,
    CategoryService,
)
from app.services.inventory import (
    InventoryProductNotFoundError,
    InventoryService,
)
from app.services.order import OrderInventoryError, OrderNotFoundError, OrderService
from app.services.product import (
    ProductError,
    ProductNotFoundError,
    ProductService,
)

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------- Пользователи ----------


@router.get(
    "/users",
    response_model=list[UserRead],
    dependencies=[Depends(require_permission(Permission.USER_READ_ANY))],
)
async def list_users(session: DbSession) -> list[UserRead]:
    """Вернуть список пользователей для просмотра администрацией."""
    statement = select(User).options(selectinload(User.roles))
    users = (await session.execute(statement)).scalars().all()
    return [UserRead.model_validate(user) for user in users]


# ---------- Категории ----------


@router.post(
    "/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(Permission.CATEGORY_WRITE))],
)
async def create_category(payload: CategoryCreate, session: DbSession) -> CategoryRead:
    """Создать категорию каталога."""
    try:
        category = await CategoryService(session).create(
            name=payload.name,
            parent_id=payload.parent_id,
            is_active=payload.is_active,
        )
    except CategoryNameConflictError as error:
        raise HTTPException(status_code=409, detail="Category name already exists") from error
    except CategoryNotFoundError as error:
        raise HTTPException(status_code=400, detail="Parent category not found") from error
    return CategoryRead.model_validate(category)


@router.patch(
    "/categories/{category_id}",
    response_model=CategoryRead,
    dependencies=[Depends(require_permission(Permission.CATEGORY_WRITE))],
)
async def update_category(
    category_id: UUID,
    payload: CategoryUpdate,
    session: DbSession,
) -> CategoryRead:
    """Изменить переданные поля категории."""
    try:
        category = await CategoryService(session).update(
            category_id,
            name=payload.name,
            parent_id=payload.parent_id,
            update_parent="parent_id" in payload.model_fields_set,
            is_active=payload.is_active,
        )
    except CategoryNotFoundError as error:
        raise HTTPException(status_code=404, detail="Category not found") from error
    except CategoryNameConflictError as error:
        raise HTTPException(status_code=409, detail="Category name already exists") from error
    except CategoryError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return CategoryRead.model_validate(category)


# ---------- Товары ----------


@router.post(
    "/products",
    response_model=ProductWithStock,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(Permission.PRODUCT_WRITE))],
)
async def create_product(payload: ProductCreate, session: DbSession) -> ProductWithStock:
    """Создать товар и начальную складскую запись."""
    try:
        product = await ProductService(session).create(
            name=payload.name,
            description=payload.description,
            price=payload.price,
            currency=payload.currency,
            category_id=payload.category_id,
            is_active=payload.is_active,
            initial_stock=payload.initial_stock,
        )
    except CategoryNotFoundError as error:
        raise HTTPException(status_code=400, detail="Category not found") from error
    except ProductError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return ProductWithStock.model_validate(product)


@router.patch(
    "/products/{product_id}",
    response_model=ProductWithStock,
    dependencies=[Depends(require_permission(Permission.PRODUCT_WRITE))],
)
async def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    session: DbSession,
) -> ProductWithStock:
    """Изменить переданные поля товара."""
    try:
        product = await ProductService(session).update(
            product_id,
            name=payload.name,
            description=payload.description,
            update_description="description" in payload.model_fields_set,
            price=payload.price,
            currency=payload.currency,
            category_id=payload.category_id,
            is_active=payload.is_active,
        )
    except ProductNotFoundError as error:
        raise HTTPException(status_code=404, detail="Product not found") from error
    except CategoryNotFoundError as error:
        raise HTTPException(status_code=400, detail="Category not found") from error
    return ProductWithStock.model_validate(product)


# ---------- Складские остатки ----------


@router.post(
    "/products/{product_id}/inventory/adjust",
    response_model=InventoryRead,
    dependencies=[Depends(require_permission(Permission.INVENTORY_ADJUST))],
)
async def adjust_inventory(
    product_id: UUID,
    payload: InventoryAdjustRequest,
    session: DbSession,
) -> InventoryRead:
    """Скорректировать общее количество товара на складе."""
    try:
        inventory = await InventoryService(session).adjust(product_id, payload.delta)
    except InventoryProductNotFoundError as error:
        raise HTTPException(status_code=404, detail="Product not found") from error
    except InventoryOperationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return InventoryRead.model_validate(inventory)


# ---------- Заказы ----------


@router.patch(
    "/orders/{order_id}/status",
    response_model=OrderRead,
    dependencies=[Depends(require_permission(Permission.ORDER_STATUS_UPDATE))],
)
async def update_order_status(
    order_id: UUID,
    payload: OrderStatusUpdate,
    session: DbSession,
) -> OrderRead:
    """Изменить статус заказа согласно допустимым переходам."""
    try:
        order = await OrderService(session).transition_order_status(
            order_id=order_id,
            to_status=payload.status,
            comment=payload.comment,
        )
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="Order not found") from error
    except InvalidOrderTransitionError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except OrderInventoryError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return OrderRead.model_validate(order)



@router.post(
    "/promo-codes",
    status_code=201,
    dependencies=[Depends(require_permission(Permission.PROMO_WRITE))],
)
async def create_promo_code(
    payload: PromoCodeCreate,
    session: DbSession,
) -> dict:
    """Создать промокод для применения при оформлении заказа."""
    promo = PromoCode(**payload.model_dump())
    session.add(promo)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Promo code already exists") from error
    return {"id": str(promo.id), "code": promo.code}
