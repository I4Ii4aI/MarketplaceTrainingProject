"""Сборка маршрутов API версии 1."""

from fastapi import APIRouter

from app.api.v1 import admin, auth, cart, catalog, health, orders, payments, refunds, webhooks

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router)
api_router.include_router(cart.router)
api_router.include_router(catalog.router)
api_router.include_router(admin.router)
api_router.include_router(orders.router)
api_router.include_router(payments.router)
api_router.include_router(refunds.router)
api_router.include_router(webhooks.router)
