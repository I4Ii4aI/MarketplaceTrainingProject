import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("seeded_db")

ALLOWED_ROLES = {"support", "finance", "auditor", "admin", "superadmin"}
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


@pytest.mark.parametrize(
    ("role", "should_allow"),
    [(role, role in ALLOWED_ROLES) for role in ALL_ROLES],
)
async def test_admin_users_rbac_matrix(
    role: str,
    should_allow: bool,
    client: AsyncClient,
    user_factory,
    auth_headers,
) -> None:
    email = f"{role}@example.com"
    await user_factory(email=email, role=role)
    headers = await auth_headers(email)

    response = await client.get("/api/v1/admin/users", headers=headers)

    expected_status = 200 if should_allow else 403
    assert response.status_code == expected_status, (
        f"role={role!r}, expected {expected_status}, got "
        f"{response.status_code}: {response.text}"
    )


async def test_admin_users_requires_authentication(client: AsyncClient) -> None:
    response = await client.get("/api/v1/admin/users")

    assert response.status_code == 401
