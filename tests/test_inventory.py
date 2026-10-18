import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.inventory import (
    InventoryOperationError,
    InventoryRepository,
    OutOfStock,
)


async def test_reserve_reduces_available(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=10)
    repo = InventoryRepository(session)

    await repo.reserve(product.id, 3)
    await session.commit()

    inv = await repo.get(product.id)
    assert inv is not None
    assert inv.reserved_qty == 3
    assert inv.available_qty == 7


async def test_reserve_more_than_available_raises(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=2)
    repo = InventoryRepository(session)

    with pytest.raises(OutOfStock):
        await repo.reserve(product.id, 5)


async def test_release_returns_to_pool(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=5)
    repo = InventoryRepository(session)

    await repo.reserve(product.id, 3)
    await repo.release(product.id, 3)
    await session.commit()

    inv = await repo.get(product.id)
    assert inv.reserved_qty == 0
    assert inv.available_qty == 5


async def test_commit_sale_moves_reserved_to_sold(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=5)
    repo = InventoryRepository(session)

    await repo.reserve(product.id, 2)
    await repo.commit_sale(product.id, 2)
    await session.commit()

    inv = await repo.get(product.id)
    assert inv.reserved_qty == 0
    assert inv.sold_qty == 2
    assert inv.available_qty == 3


async def test_commit_sale_without_reserve_fails(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=5)
    repo = InventoryRepository(session)

    with pytest.raises(InventoryOperationError):
        await repo.commit_sale(product.id, 1)


async def test_adjust_cannot_go_below_reserved_plus_sold(
    session: AsyncSession, product_factory
):
    product = await product_factory(total_qty=10)
    repo = InventoryRepository(session)

    await repo.reserve(product.id, 8)
    await session.commit()

    with pytest.raises(InventoryOperationError):
        await repo.adjust(product.id, delta=-5)