import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("seeded_db")


async def test_register_success(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "new@example.com",
            "password": "password123",
            "first_name": "New",
            "last_name": "User",
        },
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["email"] == "new@example.com"
    assert data["is_active"] is True
    assert any(role["name"] == "customer" for role in data["roles"])
    assert "password" not in data
    assert "password_hash" not in data


async def test_register_duplicate_email(
    client: AsyncClient,
    user_factory,
) -> None:
    await user_factory(email="duplicate@example.com")

    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "duplicate@example.com",
            "password": "password123",
            "first_name": "Another",
            "last_name": "User",
        },
    )

    assert response.status_code == 409


async def test_register_weak_password(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.com",
            "password": "short",
            "first_name": "Weak",
            "last_name": "Password",
        },
    )

    assert response.status_code == 422


async def test_login_success(client: AsyncClient, user_factory) -> None:
    await user_factory(email="login@example.com")

    response = await client.post(
        "/api/v1/auth/login",
        data={"username": "login@example.com", "password": "password123"},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["token_type"] == "bearer"


async def test_login_wrong_password(client: AsyncClient, user_factory) -> None:
    await user_factory(email="wrong-password@example.com")

    response = await client.post(
        "/api/v1/auth/login",
        data={"username": "wrong-password@example.com", "password": "wrong"},
    )

    assert response.status_code == 401


async def test_login_unknown_user(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        data={"username": "unknown@example.com", "password": "password123"},
    )

    assert response.status_code == 401


async def test_login_inactive_user(client: AsyncClient, user_factory) -> None:
    await user_factory(email="inactive@example.com", is_active=False)

    response = await client.post(
        "/api/v1/auth/login",
        data={"username": "inactive@example.com", "password": "password123"},
    )

    assert response.status_code == 401


async def test_refresh_success(client: AsyncClient, user_factory) -> None:
    await user_factory(email="refresh@example.com")
    login_response = await client.post(
        "/api/v1/auth/login",
        data={"username": "refresh@example.com", "password": "password123"},
    )
    assert login_response.status_code == 200, login_response.text

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_response.json()["refresh_token"]},
    )

    assert response.status_code == 200, response.text
    assert response.json()["access_token"]
    assert response.json()["refresh_token"]


async def test_refresh_rejects_access_token(client: AsyncClient, user_factory) -> None:
    await user_factory(email="wrong-token-type@example.com")
    login_response = await client.post(
        "/api/v1/auth/login",
        data={"username": "wrong-token-type@example.com", "password": "password123"},
    )
    assert login_response.status_code == 200, login_response.text

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_response.json()["access_token"]},
    )

    assert response.status_code == 401


async def test_me_returns_profile_and_permissions(
    client: AsyncClient,
    user_factory,
    auth_headers,
) -> None:
    await user_factory(email="me@example.com", role="customer")
    headers = await auth_headers("me@example.com")

    response = await client.get("/api/v1/auth/me", headers=headers)

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["email"] == "me@example.com"
    assert "product:read" in data["permissions"]
    assert "user:manage" not in data["permissions"]


async def test_me_requires_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401


async def test_me_rejects_invalid_token(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.jwt"},
    )

    assert response.status_code == 401
