from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.order import OrderStatusHistory
from app.domain.order_status import OrderStatus
from app.repositories.inventory import InventoryRepository


async def _make_order(client, headers, product_id, qty=1) -> str:
    add_response = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product_id), "qty": qty},
        headers=headers,
    )
    assert add_response.status_code == 200, add_response.text

    checkout_response = await client.post(
        "/api/v1/orders/checkout",
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert checkout_response.status_code == 201, checkout_response.text
    return checkout_response.json()["id"]


async def _change_status(client, headers, order_id, status, comment=None):
    return await client.patch(
        f"/api/v1/admin/orders/{order_id}/status",
        json={"status": status, "comment": comment},
        headers=headers,
    )


async def test_valid_order_transitions_update_history_and_inventory(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="warehouse@example.com", role="warehouse")
    warehouse_headers = await auth_headers("warehouse@example.com")
    await user_factory(email="buyer@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _make_order(client, buyer_headers, product.id, qty=2)

    statuses = ["paid", "assembling", "shipped", "delivered"]
    for status in statuses:
        response = await _change_status(
            client,
            warehouse_headers,
            order_id,
            status,
            comment=f"Moved to {status}",
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status

    history = (
        (
            await session.execute(
                select(OrderStatusHistory)
                .where(OrderStatusHistory.order_id == order_id)
                .order_by(OrderStatusHistory.created_at)
            )
        )
        .scalars()
        .all()
    )
    assert [item.status for item in history] == [
        OrderStatus.PENDING_PAYMENT,
        OrderStatus.PAID,
        OrderStatus.ASSEMBLING,
        OrderStatus.SHIPPED,
        OrderStatus.DELIVERED,
    ]

    stock = await InventoryRepository(session).get(product.id)
    assert stock is not None
    assert stock.reserved_qty == 0
    assert stock.sold_qty == 2


async def test_pending_order_can_be_cancelled_and_cancelled_is_terminal(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="warehouse@example.com", role="warehouse")
    warehouse_headers = await auth_headers("warehouse@example.com")
    await user_factory(email="buyer@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=3)
    order_id = await _make_order(client, buyer_headers, product.id, qty=2)

    cancelled = await _change_status(client, warehouse_headers, order_id, "cancelled")
    assert cancelled.status_code == 200, cancelled.text
    rejected = await _change_status(client, warehouse_headers, order_id, "paid")
    assert rejected.status_code == 400
    assert "Cannot transition" in rejected.json()["detail"]

    stock = await InventoryRepository(session).get(product.id)
    assert stock is not None
    assert stock.reserved_qty == 0
    assert stock.sold_qty == 0
    assert stock.available_qty == 3


async def test_refund_returns_sold_quantity_to_available_stock(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="warehouse@example.com", role="warehouse")
    warehouse_headers = await auth_headers("warehouse@example.com")
    await user_factory(email="buyer@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=4)
    order_id = await _make_order(client, buyer_headers, product.id, qty=1)

    paid = await _change_status(client, warehouse_headers, order_id, "paid")
    assert paid.status_code == 200, paid.text
    refunded = await _change_status(client, warehouse_headers, order_id, "refunded")
    assert refunded.status_code == 200, refunded.text

    stock = await InventoryRepository(session).get(product.id)
    assert stock is not None
    assert stock.reserved_qty == 0
    assert stock.sold_qty == 0
    assert stock.available_qty == 4


async def test_invalid_transition_is_rejected(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="warehouse@example.com", role="warehouse")
    warehouse_headers = await auth_headers("warehouse@example.com")
    await user_factory(email="buyer@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    product = await product_factory()
    order_id = await _make_order(client, buyer_headers, product.id)

    response = await _change_status(client, warehouse_headers, order_id, "shipped")

    assert response.status_code == 400
    assert "Cannot transition" in response.json()["detail"]


async def test_only_users_with_status_permission_can_update_orders(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="buyer@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    product = await product_factory()
    order_id = await _make_order(client, buyer_headers, product.id)

    response = await _change_status(client, buyer_headers, order_id, OrderStatus.CANCELLED.value)

    assert response.status_code == 403


async def test_customer_can_cancel_only_own_pending_order(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    await user_factory(email="other@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    other_headers = await auth_headers("other@example.com")
    product = await product_factory(total_qty=2)
    order_id = await _make_order(client, buyer_headers, product.id)

    forbidden_owner = await client.post(f"/api/v1/orders/{order_id}/cancel", headers=other_headers)
    cancelled = await client.post(f"/api/v1/orders/{order_id}/cancel", headers=buyer_headers)
    repeated = await client.post(f"/api/v1/orders/{order_id}/cancel", headers=buyer_headers)

    assert forbidden_owner.status_code == 404
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert repeated.status_code == 409
    stock = await InventoryRepository(session).get(product.id)
    assert stock is not None and stock.available_qty == 2


async def test_refund_from_assembling_restores_sold_stock(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="warehouse@example.com", role="warehouse")
    warehouse_headers = await auth_headers("warehouse@example.com")
    await user_factory(email="buyer@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=2)
    order_id = await _make_order(client, buyer_headers, product.id)

    assert (await _change_status(client, warehouse_headers, order_id, "paid")).status_code == 200
    assert (
        await _change_status(client, warehouse_headers, order_id, "assembling")
    ).status_code == 200
    response = await _change_status(client, warehouse_headers, order_id, "refunded")

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "refunded"
    stock = await InventoryRepository(session).get(product.id)
    assert stock is not None
    assert stock.reserved_qty == 0
    assert stock.sold_qty == 0
    assert stock.available_qty == 2
