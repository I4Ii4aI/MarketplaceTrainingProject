import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.app_settings import settings
from app.repositories.inventory import InventoryOutOfStockError, InventoryRepository

TEST_DATABASE_URL = (
    f"postgresql+asyncpg://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}"
    f"@{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}_test"
)


async def _do_reserve(product_id, SessionLocal) -> str:
    async with SessionLocal() as s:
        try:
            await InventoryRepository(s).reserve(product_id, 1)
            await s.commit()
            return "ok"
        except InventoryOutOfStockError:
            await s.rollback()
            return "out_of_stock"


async def test_two_parallel_reserves_only_one_wins(product_factory):
    product = await product_factory(total_qty=1)

    local_engine = create_async_engine(TEST_DATABASE_URL, pool_size=5)
    SessionLocal = async_sessionmaker(local_engine, expire_on_commit=False)
    try:
        results = await asyncio.gather(
            _do_reserve(product.id, SessionLocal),
            _do_reserve(product.id, SessionLocal),
        )
    finally:
        await local_engine.dispose()

    assert sorted(results) == ["ok", "out_of_stock"]


async def test_many_parallel_reserves_do_not_oversell(product_factory):
    product = await product_factory(total_qty=3)

    local_engine = create_async_engine(TEST_DATABASE_URL, pool_size=20)
    SessionLocal = async_sessionmaker(local_engine, expire_on_commit=False)
    try:
        results = await asyncio.gather(
            *[_do_reserve(product.id, SessionLocal) for _ in range(10)]
        )
    finally:
        await local_engine.dispose()

    assert results.count("ok") == 3
    assert results.count("out_of_stock") == 7

    async with SessionLocal() as s:
        inventory = await InventoryRepository(s).get(product.id)
        assert inventory is not None
        assert inventory.reserved_qty == 3
        assert inventory.available_qty == 0