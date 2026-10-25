import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.inventory import (
    InventoryOperationError,
    InventoryOutOfStockError,
    InventoryRepository,
)


async def test_reserve_reduces_available(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=10)
    repository = InventoryRepository(session)

    await repository.reserve(product.id, 3)
    await session.commit()

    inventory = await repository.get(product.id)
    assert inventory is not None
    assert inventory.reserved_qty == 3
    assert inventory.available_qty == 7


async def test_reserve_more_than_available_raises(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=2)
    repository = InventoryRepository(session)

    with pytest.raises(InventoryOutOfStockError):
        await repository.reserve(product.id, 5)


async def test_release_returns_to_pool(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=5)
    repository = InventoryRepository(session)

    await repository.reserve(product.id, 3)
    await repository.release(product.id, 3)
    await session.commit()

    inventory = await repository.get(product.id)
    assert inventory.reserved_qty == 0
    assert inventory.available_qty == 5


async def test_commit_sale_moves_reserved_to_sold(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=5)
    repository = InventoryRepository(session)

    await repository.reserve(product.id, 2)
    await repository.commit_sale(product.id, 2)
    await session.commit()

    inventory = await repository.get(product.id)
    assert inventory.reserved_qty == 0
    assert inventory.sold_qty == 2
    assert inventory.available_qty == 3


async def test_commit_sale_without_reserve_fails(session: AsyncSession, product_factory):
    product = await product_factory(total_qty=5)
    repository = InventoryRepository(session)

    with pytest.raises(InventoryOperationError):
        await repository.commit_sale(product.id, 1)


async def test_adjust_cannot_go_below_reserved_plus_sold(
    session: AsyncSession, product_factory
):
    product = await product_factory(total_qty=10)
    repository = InventoryRepository(session)

    await repository.reserve(product.id, 8)
    await session.commit()

    with pytest.raises(InventoryOperationError):
        await repository.adjust(product.id, delta=-5)