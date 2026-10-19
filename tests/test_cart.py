from decimal import Decimal

from httpx import AsyncClient


async def test_get_cart_creates_empty_cart(
    client: AsyncClient, auth_headers, user_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")

    response = await client.get("/api/v1/cart", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["items"] == []
    assert body["total"] == "0.00"
    assert body["total_items"] == 0


async def test_add_item_to_cart(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    product = await product_factory(price=Decimal("10.00"), total_qty=5)

    response = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 2},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["qty"] == 2
    assert body["items"][0]["subtotal"] == "20.00"
    assert body["total"] == "20.00"
    assert body["total_items"] == 2


async def test_add_same_product_accumulates_qty(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    product = await product_factory(total_qty=10)

    await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 2},
        headers=headers,
    )
    response = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 3},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["qty"] == 5


async def test_cannot_add_more_than_available(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    product = await product_factory(total_qty=2)

    response = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 3},
        headers=headers,
    )
    assert response.status_code == 400
    assert "not enough stock" in response.json()["detail"]


async def test_cannot_add_inactive_product(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    product = await product_factory(is_active=False)

    response = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 1},
        headers=headers,
    )
    assert response.status_code == 404


async def test_update_item_qty(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    product = await product_factory(price=Decimal("5.00"), total_qty=10)

    add = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 1},
        headers=headers,
    )
    item_id = add.json()["items"][0]["id"]

    response = await client.patch(
        f"/api/v1/cart/items/{item_id}",
        json={"qty": 4},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["qty"] == 4
    assert body["total"] == "20.00"


async def test_remove_item(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    product = await product_factory(total_qty=5)

    add = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 2},
        headers=headers,
    )
    item_id = add.json()["items"][0]["id"]

    response = await client.delete(
        f"/api/v1/cart/items/{item_id}",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_clear_cart_removes_all_items(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    products = [await product_factory(total_qty=5) for _ in range(2)]

    for product in products:
        response = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(product.id), "qty": 1},
            headers=headers,
        )
        assert response.status_code == 200, response.text

    response = await client.delete("/api/v1/cart", headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["items"] == []
    assert response.json()["total"] == "0.00"
    assert response.json()["total_items"] == 0


async def test_user_cannot_touch_another_users_cart(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="a@example.com", role="customer")
    await user_factory(email="b@example.com", role="customer")
    product = await product_factory(total_qty=5)

    headers_a = await auth_headers("a@example.com")
    headers_b = await auth_headers("b@example.com")

    add = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 1},
        headers=headers_a,
    )
    item_id = add.json()["items"][0]["id"]

    # B пытается удалить позицию A
    response = await client.delete(
        f"/api/v1/cart/items/{item_id}",
        headers=headers_b,
    )
    assert response.status_code == 404


async def test_cart_requires_auth(client: AsyncClient):
    response = await client.get("/api/v1/cart")
    assert response.status_code == 401


async def test_warehouse_cannot_use_cart(
    client: AsyncClient, auth_headers, user_factory
):
    await user_factory(email="w@example.com", role="warehouse")
    headers = await auth_headers("w@example.com")

    response = await client.get("/api/v1/cart", headers=headers)
    assert response.status_code == 403
async def test_cart_can_contain_more_than_available_if_stock_dropped(
    client: AsyncClient, auth_headers, user_factory, product_factory, session
):
    """
    В корзину можно положить 5 при стоке 5.
    Потом кто-то резервирует 3.
    Корзина всё ещё показывает 5 (это черновик), но checkout упадёт.
    """
    from app.repositories.inventory import InventoryRepository

    await user_factory(email="u@example.com", role="customer")
    headers = await auth_headers("u@example.com")
    product = await product_factory(total_qty=5)

    add = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product.id), "qty": 5},
        headers=headers,
    )
    assert add.status_code == 200

    # Параллельный процесс резервирует 3 единицы
    inv_repo = InventoryRepository(session)
    await inv_repo.reserve(product.id, 3)
    await session.commit()

    # Корзина всё ещё считает, что 5 доступно
    response = await client.get("/api/v1/cart", headers=headers)
    assert response.json()["items"][0]["qty"] == 5