from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.v1.deps import DbSession, require_permission
from app.core.permissions import Permission
from app.db.models.User import User
from app.repositories.inventory import InventoryOperationError
from app.schemas.category import CategoryCreate, CategoryRead, CategoryUpdate
from app.schemas.product import (
    InventoryAdjustRequest,
    InventoryRead,
    ProductCreate,
    ProductUpdate,
    ProductWithStock,
)
from app.schemas.user import UserRead
from app.services.category import (
    CategoryError,
    CategoryNameConflict,
    CategoryNotFound,
    CategoryService,
)
from app.services.inventory import (
    InventoryProductNotFound,
    InventoryService,
)
from app.services.product import (
    ProductError,
    ProductNotFound,
    ProductService,
)

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------- Users ----------

@router.get(
    "/users",
    response_model=list[UserRead],
    dependencies=[Depends(require_permission(Permission.USER_READ_ANY))],
)
async def list_users(session: DbSession) -> list[UserRead]:
    stmt = select(User).options(selectinload(User.roles))
    users = (await session.execute(stmt)).scalars().all()
    return [UserRead.model_validate(u) for u in users]


# ---------- Categories ----------

@router.post(
    "/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(Permission.CATEGORY_WRITE))],
)
async def create_category(payload: CategoryCreate, session: DbSession) -> CategoryRead:
    try:
        category = await CategoryService(session).create(
            name=payload.name,
            parent_id=payload.parent_id,
            is_active=payload.is_active,
        )
    except CategoryNameConflict as exc:
        raise HTTPException(status_code=409, detail="Category name already exists") from exc
    except CategoryNotFound as exc:
        raise HTTPException(status_code=400, detail="Parent category not found") from exc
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
    try:
        category = await CategoryService(session).update(
            category_id,
            name=payload.name,
            parent_id=payload.parent_id,
            is_active=payload.is_active,
        )
    except CategoryNotFound as exc:
        raise HTTPException(status_code=404, detail="Category not found") from exc
    except CategoryNameConflict as exc:
        raise HTTPException(status_code=409, detail="Category name already exists") from exc
    except CategoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CategoryRead.model_validate(category)


# ---------- Products ----------

@router.post(
    "/products",
    response_model=ProductWithStock,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(Permission.PRODUCT_WRITE))],
)
async def create_product(payload: ProductCreate, session: DbSession) -> ProductWithStock:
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
    except CategoryNotFound as exc:
        raise HTTPException(status_code=400, detail="Category not found") from exc
    except ProductError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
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
    try:
        product = await ProductService(session).update(
            product_id,
            name=payload.name,
            description=payload.description,
            price=payload.price,
            currency=payload.currency,
            category_id=payload.category_id,
            is_active=payload.is_active,
        )
    except ProductNotFound as exc:
        raise HTTPException(status_code=404, detail="Product not found") from exc
    except CategoryNotFound as exc:
        raise HTTPException(status_code=400, detail="Category not found") from exc
    return ProductWithStock.model_validate(product)


# ---------- Inventory ----------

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
    try:
        inventory = await InventoryService(session).adjust(product_id, payload.delta)
    except InventoryProductNotFound as exc:
        raise HTTPException(status_code=404, detail="Product not found") from exc
    except InventoryOperationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return InventoryRead.model_validate(inventory)