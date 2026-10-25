import json
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.order import Order
from app.db.models.payments import Payment, Webhook
from app.domain.payment_status import PaymentStatus
from app.integrations.payment_provider import MockPaymentProvider
from app.repositories.inventory import InventoryRepository

pytestmark = pytest.mark.usefixtures("seeded_db")


async def _create_order(client, headers, product_id) -> str:
    added = await client.post(
        "/api/v1/cart/items",
        json={"product_id": str(product_id), "qty": 2},
        headers=headers,
    )
    assert added.status_code == 200, added.text
    created = await client.post(
        "/api/v1/orders/checkout",
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


async def _start_payment(client, headers, order_id):
    return await client.post(f"/api/v1/payments/orders/{order_id}", headers=headers)


async def _send_webhook(client, payload: dict, *, signature: str | None = None):
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode()
    request_signature = signature or MockPaymentProvider.generate_signature(payload_bytes)
    return await client.post(
        "/api/v1/webhooks/payment",
        content=payload_bytes,
        headers={"X-Signature": request_signature, "Content-Type": "application/json"},
    )


async def test_full_payment_flow(
    client: AsyncClient, auth_headers, user_factory, product_factory, session: AsyncSession
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, headers, product.id)

    inventory = InventoryRepository(session)
    before = await inventory.get(product.id)
    assert before is not None
    assert before.reserved_qty == 2
    assert before.sold_qty == 0

    payment_response = await _start_payment(client, headers, order_id)
    assert payment_response.status_code == 200, payment_response.text
    payment_data = payment_response.json()
    assert payment_data["order_id"] == order_id
    assert payment_data["status"] == "pending"
    assert payment_data["amount"] == "20.00"
    assert payment_data["currency"] == "USD"
    assert payment_data["external_id"].startswith("mock_pay_")

    webhook_response = await _send_webhook(
        client,
        {
            "event_id": "evt_payment_success",
            "type": "payment_succeeded",
            "data": {"payment_external_id": payment_data["external_id"]},
        },
    )
    assert webhook_response.status_code == 200, webhook_response.text

    order_response = await client.get(f"/api/v1/orders/{order_id}", headers=headers)
    assert order_response.status_code == 200
    assert order_response.json()["status"] == "paid"

    await session.rollback()
    after = await inventory.get(product.id)
    assert after is not None
    assert after.reserved_qty == 0
    assert after.sold_qty == 2

    payment = await session.get(Payment, payment_data["id"])
    assert payment is not None and payment.status == PaymentStatus.SUCCEEDED


async def test_payment_initiation_is_idempotent_while_pending(
    client: AsyncClient, auth_headers, user_factory, product_factory, session: AsyncSession
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, headers, product.id)

    first = await _start_payment(client, headers, order_id)
    second = await _start_payment(client, headers, order_id)

    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    payments = (await session.execute(select(Payment))).scalars().all()
    assert len(payments) == 1


async def test_payment_cannot_be_started_for_another_users_order(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="owner@example.com", role="customer")
    await user_factory(email="other@example.com", role="customer")
    owner_headers = await auth_headers("owner@example.com")
    other_headers = await auth_headers("other@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, owner_headers, product.id)

    response = await _start_payment(client, other_headers, order_id)

    assert response.status_code == 404


async def test_payment_requires_permission(
    client: AsyncClient, auth_headers, user_factory, product_factory
):
    await user_factory(email="buyer@example.com", role="customer")
    buyer_headers = await auth_headers("buyer@example.com")
    await user_factory(email="warehouse@example.com", role="warehouse")
    warehouse_headers = await auth_headers("warehouse@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, buyer_headers, product.id)

    response = await _start_payment(client, warehouse_headers, order_id)

    assert response.status_code == 403


async def test_webhook_duplicate_success_is_idempotent(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, headers, product.id)
    payment_response = await _start_payment(client, headers, order_id)
    external_id = payment_response.json()["external_id"]
    payload = {
        "event_id": "evt_same_success",
        "type": "payment_succeeded",
        "data": {"payment_external_id": external_id},
    }

    first = await _send_webhook(client, payload)
    second = await _send_webhook(client, payload)

    assert first.status_code == second.status_code == 200
    event_rows = (await session.execute(select(Webhook))).scalars().all()
    assert len(event_rows) == 1
    assert event_rows[0].processed_at is not None
    await session.rollback()
    inventory = await InventoryRepository(session).get(product.id)
    assert inventory is not None
    assert inventory.sold_qty == 2
    assert inventory.reserved_qty == 0


async def test_webhook_unknown_payment_is_not_marked_processed(
    client: AsyncClient, session: AsyncSession
):
    payload = {
        "event_id": "evt_unknown_payment",
        "type": "payment_succeeded",
        "data": {"payment_external_id": "does-not-exist"},
    }

    first = await _send_webhook(client, payload)
    second = await _send_webhook(client, payload)

    assert first.status_code == second.status_code == 400
    events = (await session.execute(select(Webhook))).scalars().all()
    assert events == []


async def test_webhook_invalid_signature_is_rejected_without_persisting_event(
    client: AsyncClient, session: AsyncSession
):
    payload = {"event_id": "evt_invalid_signature", "type": "payment_succeeded", "data": {}}

    response = await _send_webhook(client, payload, signature="invalid-signature")

    assert response.status_code == 400
    events = (await session.execute(select(Webhook))).scalars().all()
    assert events == []


async def test_webhook_malformed_json_returns_400(client: AsyncClient):
    response = await client.post(
        "/api/v1/webhooks/payment",
        content=b"{not-json",
        headers={"X-Signature": MockPaymentProvider.generate_signature(b"{not-json")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid JSON payload"


async def test_payment_failed_webhook_allows_new_payment_attempt(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, headers, product.id)
    first = await _start_payment(client, headers, order_id)
    first_id = first.json()["id"]

    failed = await _send_webhook(
        client,
        {
            "event_id": "evt_payment_failed",
            "type": "payment_failed",
            "data": {"payment_external_id": first.json()["external_id"]},
        },
    )
    retry = await _start_payment(client, headers, order_id)

    assert failed.status_code == 200, failed.text
    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] != first_id
    await session.rollback()
    saved_payment = await session.get(Payment, first_id)
    assert saved_payment is not None
    assert saved_payment.status == PaymentStatus.FAILED


async def test_repeated_success_event_with_new_event_id_does_not_double_sell(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="buyer@example.com", role="customer")
    headers = await auth_headers("buyer@example.com")
    product = await product_factory(total_qty=5)
    order_id = await _create_order(client, headers, product.id)
    payment = await _start_payment(client, headers, order_id)

    for event_id in ("evt_success_first", "evt_success_second"):
        response = await _send_webhook(
            client,
            {
                "event_id": event_id,
                "type": "payment_succeeded",
                "data": {"payment_external_id": payment.json()["external_id"]},
            },
        )
        assert response.status_code == 200, response.text

    await session.rollback()
    inventory = await InventoryRepository(session).get(product.id)
    assert inventory is not None
    assert inventory.sold_qty == 2
    assert inventory.reserved_qty == 0
    order = await session.get(Order, order_id)
    assert order is not None and order.status.value == "paid"
