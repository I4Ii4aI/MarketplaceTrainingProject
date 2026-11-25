import hashlib
import hmac
import json
import sys
import uuid

import httpx
#костыль 2
SECRET = "super-secret-webhook-key"


if len(sys.argv) < 2:
    print("Использование: python send_webhook.py <payment_external_id> [event_id]")
    sys.exit(1)


#external_id из /api/v1/payments/orders/{order_id}
# передаем при вызове команды в терминале
# python send_webhook.py mock_pay_ef03a95717354984bd1c2d69b6a15303 [event_id]
PAYMENT_EXTERNAL_ID = sys.argv[1]

# event_id генерируется платежной системой, в нашем случае любое уникальное id
# передаем при вызове команды в терминале
# python send_webhook.py <payment_external_id> ef03a95717354984bd1c2d69b6a15303
# Если event_id не передан, генерируем случайный
EVENT_ID = sys.argv[2] if len(sys.argv) > 2 else f"evt_{uuid.uuid4().hex}"

#Тело вебхука
payload = {
    "event_id": EVENT_ID,
    "type": "payment_succeeded",
    "data": {
        "payment_external_id": PAYMENT_EXTERNAL_ID
    }
}

#Превращаем JSON в строку байт
payload_bytes = json.dumps(payload).encode("utf-8")

#Генерируем подпись (HMAC-SHA256)
signature = hmac.new(SECRET.encode("utf-8"),payload_bytes,hashlib.sha256).hexdigest()

print(f"Событие: {EVENT_ID}")
print(f"Оплата: {PAYMENT_EXTERNAL_ID}")
print(f"Подпись: {signature}")

#Отправляем POST-запрос на наш сервер
response = httpx.post(
    "http://localhost:8000/api/v1/webhooks/payment",
    content=payload_bytes,
    headers={"Content-Type": "application/json", "X-Signature": signature}
)

print(f"Статус ответа: {response.status_code}")
print(f"Ответ: {response.json()}")