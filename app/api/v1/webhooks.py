"""HTTP-маршруты для уведомлений платёжного провайдера."""

from fastapi import APIRouter, Header, HTTPException, Request

from app.api.v1.api_dependencies import DbSession
from app.services.webhook import WebhookError, WebhookService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/payment")
async def payment_webhook(
    request: Request,
    session: DbSession,
    x_signature: str = Header(..., alias="X-Signature"),
) -> dict:
    """Проверить подпись и обработать уведомление платёжного провайдера."""
    payload_bytes = await request.body()

    try:
        await WebhookService(session).process_provider_webhook(payload_bytes, x_signature)
    except WebhookError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    return {"status": "ok"}
