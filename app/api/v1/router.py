from fastapi import APIRouter

from app.api.v1 import admin, auth, cart, catalog, health

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router)
api_router.include_router(cart.router)
api_router.include_router(catalog.router)
api_router.include_router(admin.router)
