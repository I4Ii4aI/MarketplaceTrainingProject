"""Коды разрешений, используемые для контроля доступа."""

from enum import StrEnum


class Permission(StrEnum):
    """Коды операций, доступ к которым проверяется в API."""
    # Каталог
    PRODUCT_READ = "product:read"
    PRODUCT_WRITE = "product:write"
    CATEGORY_READ = "category:read"
    CATEGORY_WRITE = "category:write"

    # Складские остатки
    INVENTORY_READ = "inventory:read"
    INVENTORY_ADJUST = "inventory:adjust"

    # Корзина
    CART_MANAGE_OWN = "cart:manage:own"

    # Заказы
    ORDER_CREATE = "order:create"
    ORDER_READ_OWN = "order:read:own"
    ORDER_READ_ANY = "order:read:any"
    ORDER_CANCEL_OWN = "order:cancel:own"
    ORDER_CANCEL_ANY = "order:cancel:any"
    ORDER_STATUS_UPDATE = "order:status:update"

    # Платежи
    PAYMENT_CREATE = "payment:create"
    PAYMENT_READ_OWN = "payment:read:own"
    PAYMENT_READ_ANY = "payment:read:any"
    PAYMENT_RECONCILE = "payment:reconcile"

    # Возвраты средств
    REFUND_REQUEST = "refund:request"
    REFUND_APPROVE = "refund:approve"
    REFUND_READ_OWN = "refund:read:own"
    REFUND_READ_ANY = "refund:read:any"

    # Промокоды
    PROMO_READ = "promo:read"
    PROMO_WRITE = "promo:write"

    # Пользователи и роли
    USER_READ_OWN = "user:read:own"
    USER_READ_ANY = "user:read:any"
    USER_MANAGE = "user:manage"
    ROLE_READ = "role:read"
    ROLE_MANAGE = "role:manage"
    ROLE_ASSIGN = "role:assign"

    # Аудит
    AUDIT_READ = "audit:read"

    # Системные операции
    WEBHOOK_READ = "webhook:read"
    WEBHOOK_REPLAY = "webhook:replay"
    OUTBOX_READ = "outbox:read"
    OUTBOX_REPLAY = "outbox:replay"
    SYSTEM_SETTINGS = "system:settings"


ROLE_PERMISSIONS: dict[str, set[Permission]] = {
    "customer": {
    Permission.PRODUCT_READ, Permission.CATEGORY_READ,
    Permission.CART_MANAGE_OWN,
    Permission.ORDER_CREATE, Permission.ORDER_READ_OWN, Permission.ORDER_CANCEL_OWN,
    Permission.PAYMENT_CREATE, Permission.PAYMENT_READ_OWN,
    Permission.REFUND_REQUEST, Permission.REFUND_READ_OWN,
    Permission.USER_READ_OWN,
}, "support": {
    Permission.PRODUCT_READ, Permission.CATEGORY_READ,
    Permission.ORDER_READ_ANY, Permission.ORDER_CANCEL_ANY,
    Permission.PAYMENT_READ_ANY,
    Permission.REFUND_REQUEST, Permission.REFUND_READ_ANY,
    Permission.USER_READ_OWN, Permission.USER_READ_ANY,
}, "warehouse": {
    Permission.PRODUCT_READ, Permission.CATEGORY_READ,
    Permission.INVENTORY_READ, Permission.INVENTORY_ADJUST,
    Permission.ORDER_READ_ANY, Permission.ORDER_STATUS_UPDATE,
    Permission.USER_READ_OWN,
}, "catalog_manager": {
    Permission.PRODUCT_READ, Permission.PRODUCT_WRITE,
    Permission.CATEGORY_READ, Permission.CATEGORY_WRITE,
    Permission.INVENTORY_READ,
    Permission.USER_READ_OWN,
}, "marketing": {
    Permission.PRODUCT_READ, Permission.CATEGORY_READ,
    Permission.PROMO_READ, Permission.PROMO_WRITE,
    Permission.USER_READ_OWN,
}, "finance": {
    Permission.ORDER_READ_ANY, Permission.ORDER_CANCEL_ANY,
    Permission.PAYMENT_READ_ANY, Permission.PAYMENT_RECONCILE,
    Permission.REFUND_APPROVE, Permission.REFUND_READ_ANY,
    Permission.USER_READ_OWN, Permission.USER_READ_ANY,
    Permission.AUDIT_READ,
}, "auditor": {
    Permission.PRODUCT_READ, Permission.CATEGORY_READ,
    Permission.INVENTORY_READ,
    Permission.ORDER_READ_ANY,
    Permission.PAYMENT_READ_ANY,
    Permission.REFUND_READ_ANY,
    Permission.PROMO_READ,
    Permission.USER_READ_OWN, Permission.USER_READ_ANY,
    Permission.ROLE_READ,
    Permission.AUDIT_READ,
    Permission.WEBHOOK_READ, Permission.OUTBOX_READ,
}, "admin": {
    Permission.USER_READ_OWN, Permission.USER_READ_ANY, Permission.USER_MANAGE,
    Permission.ROLE_READ, Permission.ROLE_MANAGE, Permission.ROLE_ASSIGN,
    Permission.AUDIT_READ,
    Permission.WEBHOOK_READ, Permission.WEBHOOK_REPLAY,
    Permission.OUTBOX_READ, Permission.OUTBOX_REPLAY,
    Permission.SYSTEM_SETTINGS,
}, "superadmin": set(Permission)}
