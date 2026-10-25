"""Идемпотентное заполнение БД разрешениями, ролями и их связями."""

import asyncio
import logging

from sqlalchemy import select

from app.core.permissions import ROLE_PERMISSIONS, Permission
from app.db.database_session import async_session_factory
from app.db.models.rbac import Permission as PermissionModel
from app.db.models.rbac import Role, RolePermission

logger = logging.getLogger(__name__)


async def seed_permissions(session) -> dict[str, PermissionModel]:
    """Добавить отсутствующие разрешения и вернуть их по коду."""
    existing_permissions = (await session.execute(select(PermissionModel))).scalars().all()
    permissions_by_code = {
        permission_model.code: permission_model
        for permission_model in existing_permissions
    }

    for permission in Permission:
        if permission.value not in permissions_by_code:
            permission_model = PermissionModel(
                code=permission.value,
                description=permission.name,
            )
            session.add(permission_model)
            permissions_by_code[permission.value] = permission_model

    await session.flush()
    return permissions_by_code


async def seed_roles(
    session,
    permissions_by_code: dict[str, PermissionModel],
) -> None:
    """Создать отсутствующие роли и добавить к ним разрешения из матрицы."""
    existing_roles = (await session.execute(select(Role))).scalars().all()
    roles_by_name = {role.name: role for role in existing_roles}

    for role_name, role_permissions in ROLE_PERMISSIONS.items():
        if role_name not in roles_by_name:
            role = Role(name=role_name, description=f"Auto-seeded role: {role_name}")
            session.add(role)
            await session.flush()
            roles_by_name[role_name] = role

        role = roles_by_name[role_name]

        # Сохраняем существующие связи, чтобы повторный запуск не создавал дубли.
        assigned_role_permissions = (
            await session.execute(
                select(RolePermission).where(RolePermission.role_id == role.id)
            )
        ).scalars().all()
        assigned_permission_ids = {
            role_permission.permission_id
            for role_permission in assigned_role_permissions
        }

        for permission in role_permissions:
            permission_model = permissions_by_code[permission.value]
            if permission_model.id not in assigned_permission_ids:
                session.add(
                    RolePermission(
                        role_id=role.id,
                        permission_id=permission_model.id,
                    )
                )


async def main() -> None:
    """Добавить отсутствующие роли и разрешения в настроенную базу данных."""
    logging.basicConfig(level=logging.INFO)
    async with async_session_factory() as session:
        async with session.begin():
            permissions_by_code = await seed_permissions(session)
            await seed_roles(session, permissions_by_code)
        logger.info("Начальные разрешения и роли добавлены.")


if __name__ == "__main__":
    asyncio.run(main())
