from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func

from app.modules.role.model import Role, RoleMenu
from app.modules.role.schema import RoleRead, RoleAddOrUpdate


class RoleService:

    def _to_schema(self, role: Role) -> dict:  # ORM实体转dict
        """将Role模型转换为RoleRead schema"""
        schema = RoleRead.model_validate(role)
        return schema.model_dump(by_alias=True, exclude_none=True)  # 排除None值

    async def select_role_list(self, db: AsyncSession, role_name: str | None = None) -> list[Role]:
        """
        根据角色名称查询角色列表
        :param role_name: 角色名称
        :param db: 数据库会话
        :return: 角色列表
        """
        # 构建查询语句
        stmt = select(Role)
        if role_name:
            # 角色名称模糊查询
            stmt = stmt.where(Role.role_name.like(f"%{role_name}%")).order_by(Role.role_sort)
        result = await db.execute(stmt)
        roles = result.scalars().all()
        return list(roles)

    async def select_role_page(self, page_num: int, page_size: int, role_name: str | None, db: AsyncSession) -> tuple[
        list[dict], int]:
        """
        分页查询角色列表
        :param page_num: 页码，从 1 开始
        :param page_size: 每页数量
        :param role_name: 角色名称，为空则不过滤
        :param db: 数据库会话
        :return: 角色列表,总记录数
        """
        # 1. 构建基础查询语句，先取全部角色（不含排序与分页）
        stmt = select(Role)
        if role_name:
            # 2. 角色名称模糊查询：%关键字% 匹配任意位置
            stmt = stmt.where(Role.role_name.like(f"%{role_name}%"))
        # 3. 统计总数：把上面的查询条件包成子查询，再对子查询做 count
        #    注意：count 语句只带 where 条件，不带 order_by/offset/limit，否则统计结果会错误
        count_stmt = select(func.count()).select_from(stmt.subquery())
        result = await db.execute(count_stmt)
        # scalar() 取第一行第一列；为空时用 or 0 兜底，避免返回 None 导致前端分页计算报错
        total = result.scalar() or 0

        # 4. 拼接分页：按 role_sort 升序排列，跳过前 (page_num-1)*page_size 条，再取 page_size 条
        stmt = stmt.order_by(Role.role_sort).offset((page_num - 1) * page_size).limit(page_size)
        result = await db.execute(stmt)
        # 5. scalars() 取出结果集中每个行的第一个实体列（Role 对象），再转成 list
        roles = list(result.scalars().all())
        # 6. ORM 实体转 dict，按 alias 输出字段名并剔除 None 值，适配前端字段要求
        data = [self._to_schema(role) for role in roles]
        # 7. 返回当前页数据与总记录数
        return data, total

    async def select_role_by_role_id(self, db: AsyncSession, role_id: int) -> dict | None:
        """
        根据角色ID查询角色详情（含该角色已分配的菜单ID列表）
        :param db: 数据库会话
        :param role_id: 角色ID
        :return: 角色详情字典；角色不存在时返回 None
        """
        # 1. 按主键直接取角色实体，db.get 走主键索引/一级缓存，比 select 更高效
        role = await db.get(Role, role_id)
        if role is None:
            # 2. 角色不存在，返回 None 交由路由层决定如何响应（如 404 或业务异常）
            return None
        # 3. 单独查询该角色在 role_menu 关联表中拥有的菜单ID
        #    只 select 单列 menu_id 而非整个 RoleMenu 实体，减少不必要的字段加载
        stmt = select(RoleMenu.menu_id).where(RoleMenu.role_id == role_id)
        result = await db.execute(stmt)
        # 4. scalars() 取每行的第一列（即 menu_id 本身），再转成 list
        #    若角色尚未分配任何菜单，这里得到的是空列表 []
        menu_ids = list(
            result.scalars().all()
        )
        # 5. 先把 ORM 实体校验成 RoleRead
        #    注意：RoleRead 要求 menu_ids 字段，而 Role 实体上没有该属性，
        #    所以必须先 model_validate，再用 model_copy 补数据，不能直接 validate
        role_read = RoleRead.model_validate(role)
        # 6. model_copy(update=...) 基于原对象覆盖字段并返回新对象，不影响原实例
        #    update 传字典不触发字段级校验，但数据源是数据库，类型天然正确
        read_model_copy = role_read.model_copy(update={"menu_ids": menu_ids})
        # 7. 按 alias 输出字段名（roleId/menuIds 等）并剔除 None 值，适配前端
        return read_model_copy.model_dump(by_alias=True, exclude_none=True)