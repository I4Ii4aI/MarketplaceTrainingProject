"""HTTP-маршрут проверки доступности приложения."""

from fastapi import APIRouter

router = APIRouter()

# Локальная проверка: http://localhost:8000/api/v1/health
# Запуск сервера разработки: uvicorn main:app --reload
@router.get("/health")
async def health() -> dict[str, str]:
    """Вернуть простой ответ о доступности HTTP-приложения."""
    return {"status": "ok"}
