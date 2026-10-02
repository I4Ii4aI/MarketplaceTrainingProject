Не все сразу. Порядок такой, чтобы каждый шаг был рабочим.

Итерация 1 — пользователи и RBAC (это база для всего)
app/db/models/user.py

User — id, email (unique), password_hash, is_active, created_at

app/db/models/rbac.py

Role — id, name (unique), description

Permission — id, code (unique, вида product:write), description

UserRole — user_id, role_id (составной PK)

RolePermission — role_id, permission_id (составной PK)

Плюс app/core/permissions.py с Permission enum из предыдущего сообщения.

После этого — Alembic-миграция + seed ролей.

Итерация 2 — каталог и склад
app/db/models/catalog.py

Category — id, name, parent_id (self-FK, nullable), is_active

Product — id, category_id, name, description, price (Numeric), currency, is_active, created_at

app/db/models/inventory.py

Inventory — id, product_id (unique), warehouse_id, total_qty, reserved_qty, sold_qty

CheckConstraint: reserved_qty + sold_qty <= total_qty

warehouse_id пока можно не делать отдельной таблицей — просто поле, но сразу закладывай, что оно может стать FK.

Итерация 3 — корзина
app/db/models/cart.py

Cart — id, user_id (unique), created_at

CartItem — id, cart_id, product_id, qty

UniqueConstraint (cart_id, product_id)

Итерация 4 — заказы
app/db/models/order.py

Order — id, user_id, status (enum), subtotal, discount, total, currency, promo_code_id (nullable), created_at, paid_at, cancelled_at

OrderItem — id, order_id, product_id, qty, unit_price, name_snapshot, subtotal

OrderStatusHistory — id, order_id, from_status, to_status, actor_id, reason, created_at

app/domain/order_status.py — enum OrderStatus.

Итерация 5 — платежи и возвраты
app/db/models/payment.py

Payment — id, order_id, provider, external_id (unique, nullable до создания), amount, currency, status, idempotency_key, created_at, updated_at

Refund — id, payment_id, amount, reason, status, external_id, created_at

Итерация 6 — инфраструктурные таблицы
app/db/models/idempotency.py

IdempotencyKey — key, user_id, endpoint, request_hash, response_body (JSONB), status_code, created_at

UniqueConstraint (user_id, endpoint, key)

app/db/models/webhook.py

WebhookEvent — id, provider, external_id, payload (JSONB), signature_valid, processed_at, status, error

UniqueConstraint (provider, external_id)

app/db/models/outbox.py

OutboxEvent — id, event_type, payload (JSONB), created_at, published_at, attempts, last_error

app/db/models/audit.py

AuditLog — id, actor_id, actor_roles (JSONB), entity_type, entity_id, action, before (JSONB), after (JSONB), request_id, ip, created_at

Итерация 7 — промокоды
app/db/models/promo.py

PromoCode — id, code (unique), type (percent/fixed), value, max_uses, used_count, valid_from, valid_to, is_active

PromoCodeUsage — id, promo_code_id, user_id, order_id, created_at






# Зависимости для БД
asyncpg                  # async-драйвер Postgres
alembic                  # миграции
greenlet                 # нужен SQLAlchemy async

# Конфиг
pydantic-settings        # вместо простого python-dotenv

# Auth
python-jose[cryptography]  # JWT
passlib[argon2]            # хэш паролей
python-multipart           # для OAuth2 form-data

# Очередь и кэш
redis
arq

# Логи
structlog

# Dev
pytest
pytest-asyncio
httpx
ruff
mypy
pre-commit















Пермишены можно тестировать через матрицы
Стандартный приём — параметризовать тесты по матрице:

@pytest.mark.parametrize("role,endpoint,method,expected", MATRIX_CASES)
async def test_permissions(role, endpoint, method, expected, client):
    user = await create_user_with_role(role)
    response = await client.request(method, endpoint, headers=auth(user))
    assert response.status_code == expected

MATRIX_CASES генерируется из той же структуры, что и 
ROLE_PERMISSIONS — то есть тесты автоматически знают «кто что может», 
и расхождение между кодом и моделью сразу ловится.

Про superadmin
Полный доступ да, но:

* действия логируются в отдельный поток аудита (actor_role=superadmin) и видны финансовому аудитору;

* в проде часто запрещают логин под superadmin напрямую — только через break-glass процедуру с двумя подтверждениями.

Для учебного проекта достаточно пометить это в README как «известное упрощение».