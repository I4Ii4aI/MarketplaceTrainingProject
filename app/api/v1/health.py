from fastapi import APIRouter

router = APIRouter()

#http://localhost:8000/api/v1/health
#uvicorn main:app --reload
@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}