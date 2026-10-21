from decimal import Decimal

from httpx import AsyncClient


async def test_public_catalog_is_open(client: AsyncClient, product_factory):
    await product_factory(price=Decimal("9.99"), total_qty=5)
    response = await client.get("/api/v1/catalog/products")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    assert any(p["price"] == "9.99" for p in body["items"])
    product_data = next(p for p in body["items"] if p["price"] == "9.99")
    assert product_data["available_qty"] == 5
    assert "reserved_qty" not in product_data
    assert "sold_qty" not in product_data
    assert "total_qty" not in product_data


async def test_admin_create_category_requires_permission(
    client: AsyncClient, auth_headers, user_factory
):
    await user_factory(email="c@example.com", role="customer")
    headers = await auth_headers("c@example.com")
    response = await client.post(
        "/api/v1/admin/categories",
        json={"name": "New"},
        headers=headers,
    )
    assert response.status_code == 403


async def test_catalog_manager_can_create_category(client: AsyncClient, auth_headers, user_factory):
    await user_factory(email="cm@example.com", role="catalog_manager")
    headers = await auth_headers("cm@example.com")
    response = await client.post(
        "/api/v1/admin/categories",
        json={"name": "Books"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    assert response.json()["name"] == "Books"


async def test_category_patch_can_clear_parent_and_reject_cycles(
    client: AsyncClient, auth_headers, user_factory, category_factory
):
    await user_factory(email="cm@example.com", role="catalog_manager")
    headers = await auth_headers("cm@example.com")
    parent = await category_factory(name="parent")
    child = await category_factory(name="child")

    attach = await client.patch(
        f"/api/v1/admin/categories/{child.id}",
        json={"parent_id": str(parent.id)},
        headers=headers,
    )
    cycle = await client.patch(
        f"/api/v1/admin/categories/{parent.id}",
        json={"parent_id": str(child.id)},
        headers=headers,
    )
    detach = await client.patch(
        f"/api/v1/admin/categories/{child.id}",
        json={"parent_id": None},
        headers=headers,
    )

    assert attach.status_code == 200, attach.text
    assert attach.json()["parent_id"] == str(parent.id)
    assert cycle.status_code == 400
    assert detach.status_code == 200, detach.text
    assert detach.json()["parent_id"] is None


async def test_product_patch_can_clear_description(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="cm@example.com", role="catalog_manager")
    headers = await auth_headers("cm@example.com")
    product = await product_factory()

    response = await client.patch(
        f"/api/v1/admin/products/{product.id}",
        json={"description": None},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["description"] is None


async def test_warehouse_cannot_create_product(
    client: AsyncClient, auth_headers, user_factory, category_factory
):
    cat = await category_factory()
    await user_factory(email="w@example.com", role="warehouse")
    headers = await auth_headers("w@example.com")
    response = await client.post(
        "/api/v1/admin/products",
        json={
            "name": "P",
            "price": "1.00",
            "currency": "USD",
            "category_id": str(cat.id),
            "initial_stock": 5,
        },
        headers=headers,
    )
    assert response.status_code == 403


async def test_warehouse_can_adjust_inventory(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    product = await product_factory(total_qty=0)
    await user_factory(email="w@example.com", role="warehouse")
    headers = await auth_headers("w@example.com")
    response = await client.post(
        f"/api/v1/admin/products/{product.id}/inventory/adjust",
        json={"delta": 10},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_qty"] == 10
    assert body["available_qty"] == 10
