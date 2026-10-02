# app/db/seed.py
import asyncio
import logging

from sqlalchemy import select

from app.core.permissions import ROLE_PERMISSIONS, Permission
from app.db.models.rbac import Permission as PermissionModel
#from app.db.models.rbac import Role, RolePermission
#from app.db.session import AsyncSessionLocal

#logger = logging.getLogger(__name__)


# async def seed_permissions(session) -> dict[str, PermissionModel]:
#     existing = (await session.execute(select(PermissionModel))).scalars().all()
#     by_code = {p.code: p for p in existing}

    # for perm in Permission:
    #     if perm.value not in by_code:
    #         model = PermissionModel(code=perm.value, description=perm.name)
    #         session.add(model)
    #         by_code[perm.value] = model

    # await session.flush()
    # return by_code


# # async def seed_roles(session, perms_by_code: dict[str, PermissionModel]) -> None:
# #     existing_roles = (await session.execute(select(Role))).scalars().all()
# #     by_name = {r.name: r for r in existing_roles}
# #
# #     for role_name, perms in ROLE_PERMISSIONS.items():
# #         if role_name not in by_name:
# #             role = Role(name=role_name, description=f"Auto-seeded role: {role_name}")
# #             session.add(role)
# #             await session.flush()
# #             by_name[role_name] = role
# #
# #         role = by_name[role_name]
# #
# #         # Собираем текущие привязки
# #         current = (
# #             await session.execute(
# #                 select(RolePermission).where(RolePermission.role_id == role.id)
# #             )
# #         ).scalars().all()
# #         current_perm_ids = {rp.permission_id for rp in current}
# #
# #         for perm in perms:
# #             perm_model = perms_by_code[perm.value]
# #             if perm_model.id not in current_perm_ids:
# #                 session.add(RolePermission(role_id=role.id, permission_id=perm_model.id))
#
#
# async def main() -> None:
#     logging.basicConfig(level=logging.INFO)
#     async with AsyncSessionLocal() as session:
#         async with session.begin():
#             perms = await seed_permissions(session)
#             await seed_roles(session, perms)
#         logger.info("Seed completed.")


# if __name__ == "__main__":
#     asyncio.run(main())