from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.v1.deps import DbSession
from app.schemas.category import CategoryRead
from app.schemas.product import PaginatedProducts, ProductWithStock
from app.services.catalog_query import CatalogQueryService

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/categories", response_model=list[CategoryRead])
async def list_categories(session: DbSession) -> list[CategoryRead]:
    cats = await CatalogQueryService(session).list_active_categories()
    return [CategoryRead.model_validate(c) for c in cats]


@router.get("/products", response_model=PaginatedProducts)
async def list_products(
    session: DbSession,
    category_id: UUID | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedProducts:
    items, total = await CatalogQueryService(session).list_active_products(
        category_id=category_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedProducts(
        items=[ProductWithStock.model_validate(p) for p in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/products/{product_id}", response_model=ProductWithStock)
async def get_product(product_id: UUID, session: DbSession) -> ProductWithStock:
    product = await CatalogQueryService(session).get_active_product(product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )
    return ProductWithStock.model_validate(product)