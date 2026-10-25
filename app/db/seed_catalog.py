"""Повторяемо заполняет базу демонстрационным каталогом.

Запуск из корня проекта: ``python -m app.db.seed_catalog``.
Существующие категории, товары и остатки не изменяются.
"""

import asyncio
import logging
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database_session import async_session_factory, engine
from app.db.models.catalog import Category, Inventory, Product

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProductSeed:
    """Описывает демонстрационный товар и начальный складской остаток."""
    name: str
    description: str
    price: Decimal
    stock: int


CATALOG: dict[str, tuple[ProductSeed, ...]] = {
    "Электроника": (),
    "Смартфоны": (
        ProductSeed(
            "Демо: смартфон Nova X",
            "Смартфон с OLED-экраном и камерой 50 Мп.",
            Decimal("64990.00"),
            12,
        ),
        ProductSeed(
            "Демо: смартфон Nova Lite",
            "Лёгкий смартфон для повседневных задач.",
            Decimal("32990.00"),
            18,
        ),
        ProductSeed(
            "Демо: смартфон Pixel North",
            "Смартфон с чистой системой и ночным режимом камеры.",
            Decimal("72990.00"),
            7,
        ),
        ProductSeed(
            "Демо: смартфон Terra Mini",
            "Компактный смартфон с поддержкой быстрой зарядки.",
            Decimal("45990.00"),
            9,
        ),
    ),
    "Ноутбуки": (
        ProductSeed(
            "Демо: ноутбук Orbit 14",
            "Универсальный ноутбук с экраном 14 дюймов.",
            Decimal("89990.00"),
            6,
        ),
        ProductSeed(
            "Демо: ноутбук Orbit Pro 16",
            "Ноутбук для работы с графикой и видео.",
            Decimal("149990.00"),
            4,
        ),
        ProductSeed(
            "Демо: ноутбук StudyBook 15",
            "Ноутбук для учёбы, документов и видеозвонков.",
            Decimal("57990.00"),
            10,
        ),
        ProductSeed(
            "Демо: ноутбук GameBox 17",
            "Игровой ноутбук с дискретной видеокартой.",
            Decimal("189990.00"),
            3,
        ),
    ),
    "Аудиотехника": (
        ProductSeed(
            "Демо: наушники SoundWay",
            "Беспроводные наушники с активным шумоподавлением.",
            Decimal("12990.00"),
            15,
        ),
        ProductSeed(
            "Демо: наушники SoundWay Buds",
            "Компактные вкладыши с зарядным кейсом.",
            Decimal("6990.00"),
            22,
        ),
        ProductSeed(
            "Демо: колонка RoomBeat",
            "Портативная Bluetooth-колонка для дома и поездок.",
            Decimal("8990.00"),
            11,
        ),
        ProductSeed(
            "Демо: микрофон ClearCast",
            "USB-микрофон для звонков, стримов и записи голоса.",
            Decimal("5490.00"),
            8,
        ),
    ),
    "Аксессуары": (
        ProductSeed(
            "Демо: зарядное устройство USB-C 30 Вт",
            "Компактный сетевой адаптер с разъёмом USB-C.",
            Decimal("1990.00"),
            30,
        ),
        ProductSeed(
            "Демо: кабель USB-C 1 м", "Кабель для зарядки и передачи данных.", Decimal("790.00"), 40
        ),
        ProductSeed(
            "Демо: внешний аккумулятор 10000 мА·ч",
            "Портативный аккумулятор с быстрой зарядкой.",
            Decimal("3490.00"),
            16,
        ),
        ProductSeed(
            "Демо: чехол универсальный",
            "Защитный чехол с мягкой внутренней отделкой.",
            Decimal("1490.00"),
            25,
        ),
    ),
    "Бытовая техника": (
        ProductSeed(
            "Демо: кофеварка Morning",
            "Компактная кофеварка для приготовления напитка дома.",
            Decimal("8990.00"),
            5,
        ),
        ProductSeed(
            "Демо: чайник HeatControl",
            "Электрический чайник с выбором температуры.",
            Decimal("4290.00"),
            9,
        ),
        ProductSeed(
            "Демо: пылесос CleanHome",
            "Вертикальный беспроводной пылесос для уборки квартиры.",
            Decimal("17990.00"),
            4,
        ),
        ProductSeed(
            "Демо: блендер MixPro",
            "Настольный блендер для напитков и соусов.",
            Decimal("5990.00"),
            7,
        ),
    ),
}

CATEGORY_PARENTS = {
    "Смартфоны": "Электроника",
    "Ноутбуки": "Электроника",
    "Аудиотехника": "Электроника",
    "Аксессуары": "Электроника",
    "Бытовая техника": "Электроника",
}


async def seed_catalog(session: AsyncSession) -> tuple[int, int]:
    """Создать отсутствующие демонстрационные записи и вернуть их количество."""
    category_rows = (await session.execute(select(Category))).scalars().all()
    categories_by_name = {category.name: category for category in category_rows}
    added_categories = 0

    for category_name in CATALOG:
        if category_name not in categories_by_name:
            parent_name = CATEGORY_PARENTS.get(category_name)
            parent = categories_by_name.get(parent_name) if parent_name else None
            category = Category(
                name=category_name,
                parent_id=parent.id if parent else None,
                is_active=True,
            )
            session.add(category)
            await session.flush()
            categories_by_name[category_name] = category
            added_categories += 1

    product_rows = (await session.execute(select(Product))).scalars().all()
    products_by_name = {product.name: product for product in product_rows}
    inventory_rows = (await session.execute(select(Inventory))).scalars().all()
    inventory_product_ids = {inventory.product_id for inventory in inventory_rows}
    added_products = 0

    for category_name, products in CATALOG.items():
        category = categories_by_name[category_name]
        for product_seed in products:
            product = products_by_name.get(product_seed.name)
            if product is None:
                product = Product(
                    name=product_seed.name,
                    description=product_seed.description,
                    price=product_seed.price,
                    currency="RUB",
                    category_id=category.id,
                    is_active=True,
                )
                session.add(product)
                await session.flush()
                products_by_name[product.name] = product
                added_products += 1

            if product.id not in inventory_product_ids:
                session.add(Inventory(product_id=product.id, total_qty=product_seed.stock))
                inventory_product_ids.add(product.id)

    return added_categories, added_products


async def main() -> None:
    """Запустить заполнение демонстрационного каталога и закрыть подключения."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        async with async_session_factory() as session:
            async with session.begin():
                category_count, product_count = await seed_catalog(session)
        logger.info(
            "Catalog seed complete: added %d categories and %d products; "
            "existing records were kept unchanged.",
            category_count,
            product_count,
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
