from fastapi import APIRouter, Header, HTTPException, Request

from app.api.v1.deps import DbSession
from app.services.webhook import WebhookError, WebhookService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/payment")
async def payment_webhook(
    request: Request,
    session: DbSession,
    x_signature: str = Header(..., alias="X-Signature"),
) -> dict:
    payload_bytes = await request.body()

    try:
        await WebhookService(session).process_webhook(payload_bytes, x_signature)
    except WebhookError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"status": "ok"}
