import asyncio
from decimal import Decimal
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.order import Order
from app.repositories.inventory import InventoryRepository


async def _add_to_cart(
    client: AsyncClient,
    headers: dict[str, str],
    product_id,
    qty: int,
):
    return await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product_id), "qty": qty},
        headers=headers,
    )


async def _checkout(client: AsyncClient, headers: dict[str, str], key: str | None = None):
    return await client.post(
        "/api/v1/orders/checkout",
        headers={**headers, "Idempotency-Key": key or str(uuid4())},
    )


async def test_checkout_creates_order_reserves_stock_and_clears_cart(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    first = await product_factory(price=Decimal("10.00"), total_qty=5)
    second = await product_factory(price=Decimal("20.00"), total_qty=5)
    await _add_to_cart(client, headers, first.id, 2)
    await _add_to_cart(client, headers, second.id, 1)

    response = await _checkout(client, headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending_payment"
    assert body["total_amount"] == "40.00"
    assert body["currency"] == "USD"
    assert {item["name_snapshot"] for item in body["items"]} == {
        first.name,
        second.name,
    }
    assert {item["price_snapshot"] for item in body["items"]} == {
        "10.00",
        "20.00",
    }

    cart_response = await client.get("/api/v1/cart", headers=headers)
    assert cart_response.json()["items"] == []

    inventory = InventoryRepository(session)
    first_stock = await inventory.get(first.id)
    second_stock = await inventory.get(second.id)
    assert first_stock is not None and first_stock.reserved_qty == 2
    assert second_stock is not None and second_stock.reserved_qty == 1


async def test_checkout_rejects_empty_cart(client: AsyncClient, auth_headers, user_factory):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")

    response = await _checkout(client, headers)

    assert response.status_code == 400
    assert response.json()["detail"] == "Cart is empty"


async def test_checkout_out_of_stock_rolls_back_all_reservations(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    first = await product_factory(total_qty=5)
    second = await product_factory(total_qty=5)
    await _add_to_cart(client, headers, first.id, 3)
    await _add_to_cart(client, headers, second.id, 3)

    inventory = InventoryRepository(session)
    await inventory.reserve(second.id, 3)
    await session.commit()

    response = await _checkout(client, headers)

    assert response.status_code == 409, response.text
    await session.rollback()
    first_stock = await inventory.get(first.id)
    assert first_stock is not None and first_stock.reserved_qty == 0
    orders = (await session.execute(select(Order))).scalars().all()
    assert orders == []


async def test_checkout_idempotency_returns_the_same_order(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    another_product = await product_factory(total_qty=5)
    await _add_to_cart(client, headers, product.id, 1)
    key = str(uuid4())

    first_response = await _checkout(client, headers, key)
    await _add_to_cart(client, headers, another_product.id, 1)
    replay_response = await _checkout(client, headers, key)

    assert first_response.status_code == replay_response.status_code == 201
    assert first_response.json()["id"] == replay_response.json()["id"]
    orders = (await session.execute(select(Order))).scalars().all()
    assert len(orders) == 1
    stock = await InventoryRepository(session).get(product.id)
    assert stock is not None and stock.reserved_qty == 1
    cart = await client.get("/api/v1/cart", headers=headers)
    assert [item["product"]["id"] for item in cart.json()["items"]] == [str(another_product.id)]


async def test_concurrent_duplicate_checkout_returns_the_same_order(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    await _add_to_cart(client, headers, product.id, 1)
    key = str(uuid4())

    first, second = await asyncio.gather(
        _checkout(client, headers, key),
        _checkout(client, headers, key),
    )

    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    orders = (await session.execute(select(Order))).scalars().all()
    assert len(orders) == 1
    stock = await InventoryRepository(session).get(product.id)
    assert stock is not None and stock.reserved_qty == 1


async def test_buyer_can_read_own_order_but_not_another_users_order(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="buyer@example.com", role="customer")
    await user_factory(email="other@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    other_headers = await auth_headers("other@example.com")
    product = await product_factory(total_qty=5)
    await _add_to_cart(client, buyer_headers, product.id, 1)
    created_order = await _checkout(client, buyer_headers, str(uuid4()))
    assert created_order.status_code == 201, created_order.text
    order_id = created_order.json()["id"]

    own_order = await client.get(f"/api/v1/orders/{order_id}", headers=buyer_headers)
    other_order = await client.get(f"/api/v1/orders/{order_id}", headers=other_headers)
    order_list = await client.get("/api/v1/orders", headers=buyer_headers)

    assert own_order.status_code == 200, own_order.text
    assert other_order.status_code == 404
    assert order_list.status_code == 200, order_list.text
    assert [order["id"] for order in order_list.json()] == [order_id]


async def test_concurrent_checkouts_cannot_oversell_last_item(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="first@example.com", role="customer")
    await user_factory(email="second@example.com", role="customer")
    first_headers = await auth_headers("first@example.com")
    second_headers = await auth_headers("second@example.com")
    product = await product_factory(total_qty=1)
    first_add = await _add_to_cart(client, first_headers, product.id, 1)
    second_add = await _add_to_cart(client, second_headers, product.id, 1)
    assert first_add.status_code == second_add.status_code == 200

    first_response, second_response = await asyncio.gather(
        _checkout(client, first_headers),
        _checkout(client, second_headers),
    )

    assert sorted([first_response.status_code, second_response.status_code]) == [201, 409]
