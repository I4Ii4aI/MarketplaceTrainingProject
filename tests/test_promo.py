import asyncio
from decimal import Decimal
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.promo import DiscountType, PromoCode


async def test_marketing_can_create_promo_and_percent_cannot_exceed_100(
    client: AsyncClient, auth_headers, user_factory
):
    await user_factory(email="marketer@example.com", role="marketing")
    headers = await auth_headers("marketer@example.com")

    created = await client.post(
        "/api/v1/admin/promo-codes",
        json={
            "code": "  spring15 ",
            "discount_type": "percent",
            "discount_value": "15.00",
            "max_uses": 10,
        },
        headers=headers,
    )
    duplicate = await client.post(
        "/api/v1/admin/promo-codes",
        json={
            "code": "SPRING15",
            "discount_type": "percent",
            "discount_value": "15.00",
        },
        headers=headers,
    )
    invalid_percent = await client.post(
        "/api/v1/admin/promo-codes",
        json={
            "code": "TOOMUCH",
            "discount_type": "percent",
            "discount_value": "100.01",
        },
        headers=headers,
    )

    assert created.status_code == 201, created.text
    assert created.json()["code"] == "SPRING15"
    assert duplicate.status_code == 409
    assert invalid_percent.status_code == 422


async def _checkout(client: AsyncClient, headers: dict[str, str], promo_code: str):
    return await client.post(
        "/api/v1/orders/checkout",
        json={"promo_code": promo_code},
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )


async def _prepare_cart(
    client: AsyncClient,
    headers: dict[str, str],
    product_id,
    qty: int = 1,
) -> None:
    response = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product_id), "qty": qty},
        headers=headers,
    )
    assert response.status_code == 200, response.text


async def test_percent_promo_is_applied_to_checkout(
    client: AsyncClient, auth_headers, user_factory, product_factory, session: AsyncSession
):
    promo = PromoCode(
        code="SALE10",
        discount_type=DiscountType.PERCENT,
        discount_value=Decimal("10.00"),
    )
    session.add(promo)
    await session.commit()

    await user_factory(email="percent-buyer@example.com")
    headers = await auth_headers("percent-buyer@example.com")
    product = await product_factory(price=Decimal("1000.00"), total_qty=5)
    await _prepare_cart(client, headers, product.id)

    response = await _checkout(client, headers, " sale10 ")

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["total_amount"] == "900.00"
    assert body["discount_amount"] == "100.00"
    assert body["promo_code_id"] == str(promo.id)


async def test_fixed_promo_is_applied_to_checkout(
    client: AsyncClient, auth_headers, user_factory, product_factory, session: AsyncSession
):
    promo = PromoCode(
        code="FIXED125",
        discount_type=DiscountType.FIXED,
        discount_value=Decimal("125.00"),
    )
    session.add(promo)
    await session.commit()

    await user_factory(email="fixed-buyer@example.com")
    headers = await auth_headers("fixed-buyer@example.com")
    product = await product_factory(price=Decimal("1000.00"), total_qty=5)
    await _prepare_cart(client, headers, product.id)

    response = await _checkout(client, headers, "FIXED125")

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["total_amount"] == "875.00"
    assert body["discount_amount"] == "125.00"


async def test_minimum_order_amount_failure_does_not_consume_promo(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    promo = PromoCode(
        code="MINIMUM",
        discount_type=DiscountType.FIXED,
        discount_value=Decimal("5.00"),
        min_order_amount=Decimal("100.00"),
        max_uses=1,
    )
    session.add(promo)
    await session.commit()

    await user_factory(email="minimum-buyer@example.com")
    headers = await auth_headers("minimum-buyer@example.com")
    product = await product_factory(price=Decimal("10.00"), total_qty=5)
    await _prepare_cart(client, headers, product.id)

    response = await _checkout(client, headers, "MINIMUM")

    assert response.status_code == 409
    assert "Minimum order amount" in response.json()["detail"]
    await session.rollback()
    refreshed = await session.get(PromoCode, promo.id)
    assert refreshed is not None and refreshed.used_count == 0


async def test_cancelling_unpaid_order_releases_promo_use(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    promo = PromoCode(
        code="CANCELUSE",
        discount_type=DiscountType.FIXED,
        discount_value=Decimal("5.00"),
        max_uses=1,
    )
    session.add(promo)
    await session.commit()

    await user_factory(email="cancel-promo-buyer@example.com")
    headers = await auth_headers("cancel-promo-buyer@example.com")
    product = await product_factory(price=Decimal("10.00"), total_qty=5)
    await _prepare_cart(client, headers, product.id)

    checkout = await _checkout(client, headers, "CANCELUSE")
    assert checkout.status_code == 201, checkout.text
    assert checkout.json()["discount_amount"] == "5.00"

    cancelled = await client.post(
        f"/api/v1/orders/{checkout.json()['id']}/cancel",
        headers=headers,
    )

    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    await session.rollback()
    stored_count = await session.scalar(
        select(PromoCode.used_count).where(PromoCode.code == "CANCELUSE")
    )
    assert stored_count == 0


async def test_promo_limit_is_atomic_under_concurrent_checkouts(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    promo = PromoCode(
        code="ONLYONCE",
        discount_type=DiscountType.FIXED,
        discount_value=Decimal("100.00"),
        max_uses=1,
    )
    session.add(promo)
    await session.commit()

    product = await product_factory(price=Decimal("1000.00"), total_qty=10)

    async def checkout_as(user_idx: int):
        email = f"promo-race-{user_idx}@example.com"
        await user_factory(email=email)
        headers = await auth_headers(email)
        await _prepare_cart(client, headers, product.id)
        return await _checkout(client, headers, "ONLYONCE")

    responses = await asyncio.gather(*(checkout_as(idx) for idx in range(5)))
    statuses = [response.status_code for response in responses]

    assert statuses.count(201) == 1
    assert statuses.count(409) == 4
    for response in responses:
        if response.status_code == 201:
            assert response.json()["discount_amount"] == "100.00"

    await session.rollback()
    stored_count = await session.scalar(
        select(PromoCode.used_count).where(PromoCode.code == "ONLYONCE")
    )
    assert stored_count == 1
