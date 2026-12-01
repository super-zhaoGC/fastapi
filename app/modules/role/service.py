from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func

from app.modules.role.model import Role
from app.modules.role.schema import RoleRead


class RoleService:

    def _to_schema(self, role: Role) -> dict:
        """将Role模型转换为RoleRead schema"""
        schema = RoleRead.model_validate(role)
        return schema.model_dump(by_alias=True)

    async def select_role_list(self, db: AsyncSession, role_name: str | None = None) -> list[Role]:
        """
        根据角色名称查询角色列表
        :param role_name: 角色名称
        :param db: 数据库会话
        :return: 角色列表
        """
        # 构建查询语句
        stmt=select(Role)
        if role_name:
            # 角色名称模糊查询
            stmt=stmt.where(Role.role_name.like(f"%{role_name}%")).order_by(Role.role_sort)
        result = await db.execute(stmt)
        roles=result.scalars().all()
        return list(roles)