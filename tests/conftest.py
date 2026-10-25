from collections.abc import AsyncGenerator, Awaitable, Callable
from decimal import Decimal
from uuid import uuid4

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

import app.db.models  # noqa: F401 — register all ORM models in Base.metadata
from app.core.app_settings import settings
from app.core.authentication_security import hash_password
from app.db.database_session import get_db
from app.db.model_base import Base
from app.db.models import Category, Inventory, Product
from app.db.models.rbac import Role
from app.db.models.user import User
from app.db.seed import seed_permissions, seed_roles
from main import create_app

TEST_DATABASE_URL = (
    f"postgresql+asyncpg://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}"
    f"@{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}_test"
)

CreateUser = Callable[..., Awaitable[User]]
LoginHeaders = Callable[..., Awaitable[dict[str, str]]]
CreateCategory = Callable[..., Awaitable[Category]]
CreateProduct = Callable[..., Awaitable[Product]]


@pytest_asyncio.fixture
async def engine():
    test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        # create_all does not alter tables left by earlier test runs.
        await connection.execute(
            text("ALTER TABLE products ALTER COLUMN description DROP NOT NULL")
        )
        await connection.execute(
            text(
                "ALTER TABLE orders ADD COLUMN IF NOT EXISTS promo_code_id UUID "
                "REFERENCES promo_codes(id) ON DELETE SET NULL"
            )
        )
        await connection.execute(
            text(
                "ALTER TABLE orders ADD COLUMN IF NOT EXISTS discount_amount "
                "NUMERIC(12, 2) NOT NULL DEFAULT 0"
            )
        )
        await connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_orders_promo_code_id "
                "ON orders (promo_code_id)"
            )
        )

    yield test_engine
    await test_engine.dispose()


@pytest_asyncio.fixture
async def session(engine) -> AsyncGenerator[AsyncSession, None]:
    test_session_local = async_sessionmaker(engine, expire_on_commit=False)
    async with test_session_local() as db_session:
        yield db_session
        await db_session.rollback()


@pytest_asyncio.fixture
async def clean_db(engine) -> AsyncGenerator[None, None]:
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE TABLE refunds, webhook_events, payments, order_status_history, "
                "order_items, orders, "
                "promo_codes, "
                "idempotency_keys, cart_items, carts, inventory, products, categories, "
                "user_roles, role_permissions, users, roles, permissions "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest_asyncio.fixture
async def seeded_db(engine, clean_db: None) -> AsyncGenerator[None, None]:
    """Create the same permission and role records used by the application seed."""
    test_session_local = async_sessionmaker(engine, expire_on_commit=False)
    async with test_session_local() as db_session:
        async with db_session.begin():
            permissions = await seed_permissions(db_session)
            await seed_roles(db_session, permissions)
    yield


@pytest_asyncio.fixture
async def user_factory(
    engine,
    seeded_db: None,
) -> AsyncGenerator[CreateUser, None]:
    test_session_local = async_sessionmaker(engine, expire_on_commit=False)

    async def create_user(
        email: str,
        password: str = "password123",
        role: str = "customer",
        is_active: bool = True,
    ) -> User:
        async with test_session_local() as db_session:
            async with db_session.begin():
                role_model = (
                    await db_session.execute(select(Role).where(Role.name == role))
                ).scalar_one()
                user = User(
                    email=email,
                    password_hash=hash_password(password),
                    first_name="Test",
                    last_name="User",
                    is_active=is_active,
                )
                user.roles.append(role_model)
                db_session.add(user)
                await db_session.flush()
                user_id = user.id

        # Return a detached object with the relationships tests may inspect already loaded.
        async with test_session_local() as db_session:
            statement = (
                select(User)
                .where(User.id == user_id)
                .options(selectinload(User.roles).selectinload(Role.permissions))
            )
            return (await db_session.execute(statement)).scalar_one()

    yield create_user


@pytest_asyncio.fixture
async def client(engine) -> AsyncGenerator[AsyncClient, None]:
    """Route all request-scoped DB sessions to the isolated test database."""
    test_session_local = async_sessionmaker(engine, expire_on_commit=False)
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with test_session_local() as db_session:
            yield db_session

    # This must be the exact get_db object used by Depends in app.api.v1.api_dependencies.
    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://test") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_headers(
    client: AsyncClient,
) -> AsyncGenerator[LoginHeaders, None]:
    async def login(email: str, password: str = "password123") -> dict[str, str]:
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": password},
        )
        assert response.status_code == 200, response.text
        access_token = response.json()["access_token"]
        return {"Authorization": f"Bearer {access_token}"}

    yield login


@pytest_asyncio.fixture
async def category_factory(engine, seeded_db) -> AsyncGenerator[CreateCategory, None]:
    test_session_local = async_sessionmaker(engine, expire_on_commit=False)

    async def create_category(
        name: str | None = None,
        is_active: bool = True,
    ) -> Category:
        async with test_session_local() as db_session:
            async with db_session.begin():
                category = Category(
                    name=name or f"cat-{uuid4().hex[:8]}",
                    is_active=is_active,
                )
                db_session.add(category)
                await db_session.flush()
                category_id = category.id

        async with test_session_local() as db_session:
            statement = select(Category).where(Category.id == category_id)
            return (await db_session.execute(statement)).scalar_one()

    yield create_category


@pytest_asyncio.fixture
async def product_factory(
    engine,
    seeded_db,
    category_factory: CreateCategory,
) -> AsyncGenerator[CreateProduct, None]:
    test_session_local = async_sessionmaker(engine, expire_on_commit=False)

    async def create_product(
        *,
        price: Decimal = Decimal("10.00"),
        total_qty: int = 10,
        category: Category | None = None,
        is_active: bool = True,
    ) -> Product:
        cat = category or await category_factory()

        async with test_session_local() as db_session:
            async with db_session.begin():
                product = Product(
                    name=f"prod-{uuid4().hex[:8]}",
                    description="test",
                    price=price,
                    currency="USD",
                    category_id=cat.id,
                    is_active=is_active,
                )
                db_session.add(product)
                await db_session.flush()
                db_session.add(Inventory(product_id=product.id, total_qty=total_qty))
                product_id = product.id

        # Перечитываем с подгруженным складом
        async with test_session_local() as db_session:
            statement = (
                select(Product)
                .where(Product.id == product_id)
                .options(selectinload(Product.inventory))
            )
            return (await db_session.execute(statement)).scalar_one()

    yield create_product
