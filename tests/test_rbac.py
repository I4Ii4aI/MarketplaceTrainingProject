import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("seeded_db")

ALL_ROLES = [
    "customer",
    "support",
    "warehouse",
    "catalog_manager",
    "marketing",
    "finance",
    "auditor",
    "admin",
    "superadmin",
]

# Ключ матрицы — метод и шаблон маршрута, значение — роли с нужным permission.
# Шаблоны с {category_id}/{product_id} получают реальные ID в тесте ниже.
MATRIX: dict[tuple[str, str], set[str]] = {
    ("GET", "/api/v1/admin/users"): {
        "support", "finance", "auditor", "admin", "superadmin",
    },
    ("POST", "/api/v1/admin/categories"): {
        "catalog_manager", "superadmin",
    },
    ("PATCH", "/api/v1/admin/categories/{category_id}"): {
        "catalog_manager", "superadmin",
    },
    ("POST", "/api/v1/admin/products"): {
        "catalog_manager", "superadmin",
    },
    ("PATCH", "/api/v1/admin/products/{product_id}"): {
        "catalog_manager", "superadmin",
    },
    ("POST", "/api/v1/admin/products/{product_id}/inventory/adjust"): {
        "warehouse", "superadmin",
    },
}

SUCCESS_STATUS = {
    ("GET", "/api/v1/admin/users"): 200,
    ("POST", "/api/v1/admin/categories"): 201,
    ("PATCH", "/api/v1/admin/categories/{category_id}"): 200,
    ("POST", "/api/v1/admin/products"): 201,
    ("PATCH", "/api/v1/admin/products/{product_id}"): 200,
    ("POST", "/api/v1/admin/products/{product_id}/inventory/adjust"): 200,
}

CASES = [
    (method, path, role, role in allowed_roles)
    for (method, path), allowed_roles in MATRIX.items()
    for role in ALL_ROLES
]


async def _request_for_case(
    *,
    client: AsyncClient,
    method: str,
    path_template: str,
    role: str,
    headers: dict[str, str],
    category_factory,
    product_factory,
):
    """Create any resources required by the route, then send its request."""
    payload = None
    path = path_template

    if path_template == "/api/v1/admin/categories":
        payload = {"name": f"category-{role}"}
    elif path_template == "/api/v1/admin/categories/{category_id}":
        category = await category_factory(name=f"category-{role}")
        path = path_template.replace("{category_id}", str(category.id))
        payload = {"name": f"updated-category-{role}"}
    elif path_template == "/api/v1/admin/products":
        category = await category_factory(name=f"category-{role}")
        payload = {
            "name": f"product-{role}",
            "description": "RBAC test product",
            "price": "10.00",
            "currency": "USD",
            "category_id": str(category.id),
            "initial_stock": 1,
        }
    elif path_template == "/api/v1/admin/products/{product_id}":
        product = await product_factory()
        path = path_template.replace("{product_id}", str(product.id))
        payload = {"name": f"updated-product-{role}"}
    elif path_template == "/api/v1/admin/products/{product_id}/inventory/adjust":
        product = await product_factory(total_qty=10)
        path = path_template.replace("{product_id}", str(product.id))
        payload = {"delta": 1}

    return await client.request(method, path, json=payload, headers=headers)


@pytest.mark.parametrize(
    ("method", "path_template", "role", "should_allow"),
    CASES,
)
async def test_admin_rbac_matrix(
    method: str,
    path_template: str,
    role: str,
    should_allow: bool,
    client: AsyncClient,
    user_factory,
    auth_headers,
    category_factory,
    product_factory,
) -> None:
    email = f"{role}@example.com"
    await user_factory(email=email, role=role)
    headers = await auth_headers(email)

    response = await _request_for_case(
        client=client,
        method=method,
        path_template=path_template,
        role=role,
        headers=headers,
        category_factory=category_factory,
        product_factory=product_factory,
    )

    expected_status = SUCCESS_STATUS[(method, path_template)] if should_allow else 403
    assert response.status_code == expected_status, (
        f"role={role!r}, {method} {path_template}, expected {expected_status}, "
        f"got {response.status_code}: {response.text}"
    )


@pytest.mark.parametrize(("method", "path_template"), MATRIX)
async def test_admin_endpoints_require_authentication(
    method: str,
    path_template: str,
    client: AsyncClient,
    category_factory,
    product_factory,
) -> None:
    # Prepare valid paths and bodies so this assertion isolates authentication.
    path = path_template
    payload = None
    if "{category_id}" in path_template:
        category = await category_factory()
        path = path_template.replace("{category_id}", str(category.id))
        payload = {"name": "updated-category"}
    elif path_template == "/api/v1/admin/categories":
        payload = {"name": "new-category"}
    elif path_template == "/api/v1/admin/products":
        category = await category_factory()
        payload = {
            "name": "new-product",
            "description": "RBAC authentication test product",
            "price": "10.00",
            "currency": "USD",
            "category_id": str(category.id),
            "initial_stock": 1,
        }
    elif path_template == "/api/v1/admin/products/{product_id}":
        product = await product_factory()
        path = path_template.replace("{product_id}", str(product.id))
        payload = {"name": "updated-product"}
    elif "{product_id}" in path_template:
        product = await product_factory()
        path = path_template.replace("{product_id}", str(product.id))
        payload = {"delta": 1}

    response = await client.request(method, path, json=payload)

    assert response.status_code == 401, (
        f"{method} {path_template}: expected 401, got "
        f"{response.status_code}: {response.text}"
    )
