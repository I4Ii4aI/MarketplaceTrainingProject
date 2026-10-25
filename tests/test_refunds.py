import json
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.refund import Refund
from app.domain.refund_status import RefundStatus
from app.integrations.payment_provider import MockPaymentProvider
from app.repositories.inventory import InventoryRepository

pytestmark = pytest.mark.usefixtures("seeded_db")


async def _send_webhook(client: AsyncClient, payload: dict) -> None:
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode()
    signature = MockPaymentProvider.generate_signature(payload_bytes)
    response = await client.post(
        "/api/v1/webhooks/payment",
        content=payload_bytes,
        headers={"X-Signature": signature, "Content-Type": "application/json"},
    )
    assert response.status_code == 200, response.text


async def _create_paid_order(client, headers, product_id, *, qty: int = 2):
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
    order_id = order_response.json()["id"]

    payment_response = await client.post(
        f"/api/v1/payments/orders/{order_id}", headers=headers
    )
    assert payment_response.status_code == 200, payment_response.text
    payment = payment_response.json()
    await _send_webhook(
        client,
        {
            "event_id": f"evt-payment-{uuid4().hex}",
            "type": "payment_succeeded",
            "data": {"payment_external_id": payment["external_id"]},
        },
    )
    return order_id, payment


async def test_full_refund_flow_is_idempotent_and_releases_stock(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="refund-customer@example.com", role="customer")
    await user_factory(email="refund-finance@example.com", role="finance")
    customer_headers = await auth_headers("refund-customer@example.com")
    finance_headers = await auth_headers("refund-finance@example.com")
    product = await product_factory(total_qty=5)
    order_id, payment = await _create_paid_order(
        client, customer_headers, product.id, qty=2
    )

    refund_response = await client.post(
        f"/api/v1/refunds/orders/{order_id}",
        json={"amount": "20.00", "reason": "Defective item"},
        headers=customer_headers,
    )
    assert refund_response.status_code == 201, refund_response.text
    refund_id = refund_response.json()["id"]
    assert refund_response.json()["status"] == RefundStatus.REQUESTED

    approval_response = await client.post(
        f"/api/v1/refunds/{refund_id}/approve", headers=finance_headers
    )
    assert approval_response.status_code == 200, approval_response.text
    external_refund_id = approval_response.json()["external_id"]
    assert approval_response.json()["status"] == RefundStatus.PROCESSING

    payload = {
        "event_id": f"evt-refund-{uuid4().hex}",
        "type": "refund_succeeded",
        "data": {"refund_external_id": external_refund_id},
    }
    await _send_webhook(client, payload)

    # A second provider event for the same refund must not restock twice.
    payload["event_id"] = f"evt-refund-duplicate-{uuid4().hex}"
    await _send_webhook(client, payload)

    order_response = await client.get(
        f"/api/v1/orders/{order_id}", headers=customer_headers
    )
    assert order_response.status_code == 200
    assert order_response.json()["status"] == "refunded"

    await session.rollback()
    inventory = await InventoryRepository(session).get(product.id)
    assert inventory is not None
    assert inventory.reserved_qty == 0
    assert inventory.sold_qty == 0
    assert inventory.available_qty == 5

    refund = await session.get(Refund, refund_id)
    assert refund is not None
    assert refund.status == RefundStatus.SUCCEEDED
    assert payment["amount"] == "20.00"


async def test_partial_refund_does_not_restock_whole_order(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
    session: AsyncSession,
):
    await user_factory(email="partial-refund-customer@example.com", role="customer")
    await user_factory(email="partial-refund-finance@example.com", role="finance")
    customer_headers = await auth_headers("partial-refund-customer@example.com")
    finance_headers = await auth_headers("partial-refund-finance@example.com")
    product = await product_factory(total_qty=5)
    order_id, _ = await _create_paid_order(
        client, customer_headers, product.id, qty=2
    )

    refund_response = await client.post(
        f"/api/v1/refunds/orders/{order_id}",
        json={"amount": "5.00", "reason": "Partial compensation"},
        headers=customer_headers,
    )
    assert refund_response.status_code == 201, refund_response.text
    refund_id = refund_response.json()["id"]
    approval_response = await client.post(
        f"/api/v1/refunds/{refund_id}/approve", headers=finance_headers
    )
    assert approval_response.status_code == 200, approval_response.text

    await _send_webhook(
        client,
        {
            "event_id": f"evt-partial-refund-{uuid4().hex}",
            "type": "refund_succeeded",
            "data": {"refund_external_id": approval_response.json()["external_id"]},
        },
    )

    order_response = await client.get(
        f"/api/v1/orders/{order_id}", headers=customer_headers
    )
    assert order_response.json()["status"] == "paid"

    await session.rollback()
    inventory = await InventoryRepository(session).get(product.id)
    assert inventory is not None
    assert inventory.sold_qty == 2
    assert inventory.available_qty == 3


async def test_pending_refunds_reserve_amount_and_prevent_over_refund(
    client: AsyncClient,
    auth_headers,
    user_factory,
    product_factory,
):
    await user_factory(email="over-refund-customer@example.com", role="customer")
    customer_headers = await auth_headers("over-refund-customer@example.com")
    product = await product_factory(total_qty=5)
    order_id, _ = await _create_paid_order(
        client, customer_headers, product.id, qty=2
    )

    first = await client.post(
        f"/api/v1/refunds/orders/{order_id}",
        json={"amount": "12.00", "reason": "First request"},
        headers=customer_headers,
    )
    second = await client.post(
        f"/api/v1/refunds/orders/{order_id}",
        json={"amount": "9.00", "reason": "Would exceed payment"},
        headers=customer_headers,
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 400
    assert "Max refundable is 8.00" in second.json()["detail"]
