from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models.order import Order
from app.domain.order_status import OrderStatus
from app.repositories.inventory import InventoryRepository
from app.repositories.order import OrderRepository
from app.services.order import OrderService
from app.workers.tasks.expire_orders import cancel_unpaid_orders


async def _create_order(client, headers, product_id, qty: int = 1) -> str:
    cart_response = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product_id), "qty": qty},
        headers=headers,
    )
    assert cart_response.status_code == 200, cart_response.text

    order_response = await client.post(
        "/api/v1/orders/checkout",
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert order_response.status_code == 201, order_response.text
    return order_response.json()["id"]


def _test_session_factory(session: AsyncSession):
    return async_sessionmaker(bind=session.bind, expire_on_commit=False)


async def test_cancel_unpaid_orders_releases_reserved_stock(
    session: AsyncSession,
    product_factory,
    user_factory,
    client,
    auth_headers,
):
    await user_factory(email="worker-customer@example.com", role="customer")
    headers = await auth_headers("worker-customer@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, headers, product.id, qty=2)

    inventory = InventoryRepository(session)
    before = await inventory.get(product.id)
    assert before is not None
    assert before.reserved_qty == 2
    assert before.available_qty == 3

    await session.execute(
        update(Order)
        .where(Order.id == order_id)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=16))
    )
    await session.commit()

    await cancel_unpaid_orders(
        {
            "session_factory": _test_session_factory(session),
            "payment_timeout_minutes": 15,
        }
    )

    await session.rollback()
    order = await OrderRepository(session).get(UUID(order_id))
    assert order is not None
    assert order.status == OrderStatus.CANCELLED
    assert any(
        entry.status == OrderStatus.CANCELLED
        and entry.comment == "Cancelled automatically due to payment timeout"
        for entry in order.status_history
    )

    after = await inventory.get(product.id)
    assert after is not None
    await session.refresh(after)
    assert after.reserved_qty == 0
    assert after.sold_qty == 0
    assert after.available_qty == 5


async def test_cancel_unpaid_orders_keeps_recent_pending_order(
    session: AsyncSession,
    product_factory,
    user_factory,
    client,
    auth_headers,
):
    await user_factory(email="recent-worker-customer@example.com", role="customer")
    headers = await auth_headers("recent-worker-customer@example.com")
    product = await product_factory(total_qty=4)
    order_id = await _create_order(client, headers, product.id, qty=1)

    await cancel_unpaid_orders(
        {
            "session_factory": _test_session_factory(session),
            "payment_timeout_minutes": 15,
        }
    )

    await session.rollback()
    order = await OrderRepository(session).get(UUID(order_id))
    assert order is not None
    assert order.status == OrderStatus.PENDING_PAYMENT

    inventory = await InventoryRepository(session).get(product.id)
    assert inventory is not None
    assert inventory.reserved_qty == 1
    assert inventory.available_qty == 3


async def test_cancel_unpaid_orders_does_not_cancel_paid_order(
    session: AsyncSession,
    product_factory,
    user_factory,
    client,
    auth_headers,
):
    await user_factory(email="paid-worker-customer@example.com", role="customer")
    headers = await auth_headers("paid-worker-customer@example.com")
    product = await product_factory(total_qty=3)
    order_id = await _create_order(client, headers, product.id, qty=1)

    await session.execute(
        update(Order)
        .where(Order.id == order_id)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=16))
    )
    await session.commit()
    await OrderService(session).transition_order_status(
        order_id=UUID(order_id),
        to_status=OrderStatus.PAID,
        comment="Paid before expiry worker ran",
    )

    await cancel_unpaid_orders(
        {
            "session_factory": _test_session_factory(session),
            "payment_timeout_minutes": 15,
        }
    )

    await session.rollback()
    order = await OrderRepository(session).get(UUID(order_id))
    assert order is not None
    assert order.status == OrderStatus.PAID

    inventory = await InventoryRepository(session).get(product.id)
    assert inventory is not None
    assert inventory.reserved_qty == 0
    assert inventory.sold_qty == 1
