from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func

from app.core.exception_handler import ServiceError
from app.modules.role.model import Role, RoleMenu
from app.modules.role.schema import RoleRead, RoleAddOrUpdate


class RoleService:

    def _to_schema(self, role: Role, menu_ids: list[int] | None = None) -> dict:  # ORM实体转dict
        """将Role模型转换为RoleRead schema

        menu_ids 不在 Role 实体上（它存在 role_menu 关联表里），所以由调用方查好后传进来；
        RoleRead 里 menu_ids 默认是空列表，不传就是「该角色未分配菜单」。
        """
        schema = RoleRead.model_validate(role)
        if menu_ids is not None:
            schema = schema.model_copy(update={"menu_ids": menu_ids})
        return schema.model_dump(by_alias=True, exclude_none=True)  # 排除None值

    async def _menu_ids_map(self, db: AsyncSession, role_ids: list[int]) -> dict[int, list[int]]:
        """批量查询多个角色已分配的菜单ID，返回 {role_id: [menu_id, ...]}

        一次 SQL 查完，避免在循环里逐个角色查（N+1 查询）。
        """
        if not role_ids:
            return {}
        stmt = select(RoleMenu.role_id, RoleMenu.menu_id).where(RoleMenu.role_id.in_(role_ids))
        rows = (await db.execute(stmt)).all()
        menu_map: dict[int, list[int]] = {}  # 角色ID -> 菜单ID列表
        for role_id, menu_id in rows:
            menu_map.setdefault(role_id, []).append(menu_id)
        return menu_map

    async def select_role_list(self, db: AsyncSession, role_name: str | None = None) -> list[dict]:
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
        roles = list(result.scalars().all())
        # 批量补上每个角色的菜单ID，再统一转成前端要的 dict
        menu_map = await self._menu_ids_map(db, [role.role_id for role in roles])
        return [self._to_schema(role, menu_map.get(role.role_id, [])) for role in roles]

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
        # 6. 批量补菜单ID并转 dict，按 alias 输出字段名、剔除 None 值，适配前端字段要求
        menu_map = await self._menu_ids_map(db, [role.role_id for role in roles])
        data = [self._to_schema(role, menu_map.get(role.role_id, [])) for role in roles]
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
        # 5. 走统一的 _to_schema，把查到的 menu_ids 一起带上
        #    （RoleRead 里 menu_ids 有默认空列表，所以直接传实体校验不会报 Field required）
        # 6. 按 alias 输出字段名（roleId/menuIds 等）并剔除 None 值，适配前端
        return self._to_schema(role, menu_ids)

    async def _insert_role_menu(self, db: AsyncSession, role_id: int, menu_ids: list[int])->int:
        """
        插入角色菜单关联记录
        :param db: 数据库会话
        :param role_id: 角色ID
        :param menu_ids: 菜单ID列表
        :return: 是否插入成功
        """
        if not menu_ids:
            return 1
        role_menu_list=[RoleMenu(role_id=role_id,menu_id=menu_id) for menu_id in menu_ids]
        db.add_all(role_menu_list)
        # await db.commit()
        return len(role_menu_list)

    async def insert_role(self, db: AsyncSession, role_data: dict)->int:
        """
        插入角色记录
        :param db: 数据库会话
        :param role_data: 角色数据字典，包含 role_name, role_sort, menu_ids
        :return: 角色ID
        """
        role=Role(
            role_name=role_data.get("role_name") or"",
            role_sort=role_data.get("role_sort") or 0,
        )
        db.add(role)
        await db.flush()

        rows=await self._insert_role_menu(db=db, role_id=role.role_id, menu_ids=role_data.get("menu_ids") or [])
        await db.commit()
        return rows

    async def update_role(self, db: AsyncSession, role_data: dict)->int:
        """
        更新角色记录
        :param db: 数据库会话
        :param role_data: 角色数据字典，包含 role_id, role_name, role_sort, menu_ids
        :return: 是否更新成功
        """
        # 1. 从入参取出角色主键 role_id
        role_id=role_data.get("role_id")

        # 2. 按主键取角色实体，db.get 走主键索引/一级缓存，比 select 更高效
        role=await db.get(Role, role_id)
        if role is None:
            # 3. 角色不存在，抛业务异常交给全局异常处理器统一转成错误响应
            raise ServiceError("角色不存在")
        # 4. 局部更新：只覆盖传了值的字段，没传的字段保持原值（部分更新语义）
        if role_data.get("role_name"):
            role.role_name=role_data["role_name"]
        if role_data.get("role_sort"):
            role.role_sort=role_data["role_sort"]

        # 5. 角色已存在且字段已赋值，固定返回 1 表示更新成功
        rows=1

        # 6. 删除旧的关联/角色数据
        #    注意：此处 delete 的目标是 RoleMenu 关联表
        stmt=delete(RoleMenu).where(RoleMenu.role_id==role_id)
        await db.execute(stmt)
        # 7. 重建角色与菜单的关联：按最新的 menu_ids 插入关联记录
        #    menu_ids 为空列表时表示该角色不再分配任何菜单
        await self._insert_role_menu(db, role_id, role_data.get("menu_ids") or [])
        # 8. 提交事务，使角色字段更新与关联变更一起生效
        await db.commit()
        return rows

    async def delete_role_by_ids(self, db: AsyncSession, role_ids: list[int])->int:
        """
        删除角色记录
        :param db: 数据库会话
        :param role_ids: 角色ID列表
        :return: 是否删除成功
        """
        # 1. 用 in_ 批量查出待删除的角色实体
        stmt = select(Role).where(Role.role_id.in_(role_ids))
        result = await db.execute(stmt)
        roles = result.scalars().all()
        # 2. 逐个删除角色实体，ORM 只做标记，真正落库在 commit 时
        for role in roles:
            await db.delete(role)
        # 3. 同步清理 role_menu 关联表，避免留下指向已删角色的脏数据
        where = delete(RoleMenu).where(RoleMenu.role_id.in_(role_ids))
        await db.execute(where)
        # 4. 提交事务，角色与关联表的删除一次性生效
        await db.commit()
        # 5. 返回实际删除的角色数量（不存在的 ID 不计入）
        return len(roles)