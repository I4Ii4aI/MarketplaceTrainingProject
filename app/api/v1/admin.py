from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.v1.deps import DbSession, require_permission
from app.core.permissions import Permission
from app.db.models.User import User
from app.schemas.user import UserRead

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/users",
    response_model=list[UserRead],
    dependencies=[Depends(require_permission(Permission.USER_READ_ANY))],
)
async def list_users(session: DbSession) -> list[UserRead]:
    stmt = select(User).options(selectinload(User.roles))
    users = (await session.execute(stmt)).scalars().all()
    return [UserRead.model_validate(user) for user in users]