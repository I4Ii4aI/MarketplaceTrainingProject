"""Публичные HTTP-маршруты категорий и товаров каталога."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.v1.api_dependencies import DbSession
from app.schemas.category import CategoryRead
from app.schemas.product import PaginatedProducts, ProductCatalogRead
from app.services.catalog_query import CatalogQueryService

if TYPE_CHECKING:
    from app.db.models.catalog import Product

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/categories", response_model=list[CategoryRead])
async def list_categories(session: DbSession) -> list[CategoryRead]:
    """Вернуть активные категории каталога."""
    categories = await CatalogQueryService(session).list_active_categories()
    return [CategoryRead.model_validate(category) for category in categories]


@router.get("/products", response_model=PaginatedProducts)
async def list_products(
    session: DbSession,
    category_id: UUID | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedProducts:
    """Вернуть страницу активных товаров с необязательным фильтром по категории."""
    items, total = await CatalogQueryService(session).list_active_products(
        category_id=category_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedProducts(
        items=[_to_catalog_product(product) for product in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/products/{product_id}", response_model=ProductCatalogRead)
async def get_product(product_id: UUID, session: DbSession) -> ProductCatalogRead:
    """Вернуть активный товар каталога по идентификатору."""
    product = await CatalogQueryService(session).get_active_product(product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )
    return _to_catalog_product(product)


def _to_catalog_product(product: Product) -> ProductCatalogRead:
    """Подготовить публичное представление товара с доступным остатком."""
    product_payload = ProductCatalogRead.model_validate(product).model_dump()
    product_payload["available_qty"] = (
        product.inventory.available_qty if product.inventory else 0
    )
    return ProductCatalogRead.model_validate(product_payload)
