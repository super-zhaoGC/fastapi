"""
菜单服务层

职责：
- 按用户维度查询其可见菜单（管理员返回全部菜单，普通用户按角色关联过滤）
- 将 ORM 菜单实体序列化为前端所需的驼峰字段字典
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.menu.model import Menu
from app.modules.menu.schema import MenuRead
from app.modules.role.model import RoleMenu, Role
from app.modules.user.model import UserRole
from app.utils.constants import RoleIdConstants


class MenuService:
    """菜单服务

    菜单的可见范围由「用户 -> 角色 -> 菜单」三级关联决定：
    user_role 关联用户与角色，role_menu 关联角色与菜单。
    """

    def _to_schema(self, menu: Menu, children: list[dict]|None=None) -> dict:
        """菜单模型转换为读取模型

        :param menu: ORM 菜单实体
        :param children: 子菜单字典列表
        :return: 按驼峰别名（menuId/menuName 等）输出的菜单字典
        """
        # 1. Pydantic 依据 from_attributes 配置，直接读取 ORM 实体属性完成校验
        #    by_alias=True 让输出字段名变成 menuId/menuName/parentId 等前端约定的驼峰形式
        data = MenuRead.model_validate(menu).model_dump(by_alias=True)
        # 2. children 只在存在子节点时才写入，避免多余的空 children 字段干扰前端判断
        if children:
            data['children'] = children
        return data

    async def select_menu_by_user_id(self, db: AsyncSession, user_id: int | None, menu_name: str | None) -> list[Menu]:
        """
        根据用户ID查询菜单

        :param db: 数据库会话
        :param user_id: 用户ID；传 None 表示不按用户过滤（用于管理员查询全部菜单）
        :param menu_name: 菜单名称关键字，为空则不过滤
        :return: 菜单实体列表（按 menu_sort 升序）
        """
        # 1. 以菜单表为主体构建查询语句
        stmt = select(Menu)
        if user_id is not None:
            # 2. 需要按用户过滤时，关联「角色-菜单」表与角色表
            #    注意: 这里并未把 UserRole 接入 join 链，
            #    where(UserRole.user_id == user_id) 会让 user_role 以隐式交叉连接进入 FROM，
            #    用户条件只作用于 user_role 分支，实际并不能限制 menu 表的返回范围
            stmt = (
                stmt.outerjoin(RoleMenu, RoleMenu.menu_id == Menu.menu_id)
                .outerjoin(UserRole, RoleMenu.role_id == UserRole.role_id)
                .where(UserRole.user_id == user_id)
            )
        if menu_name:
            # 3. 菜单名称模糊匹配：%关键字% 可命中名称的任意位置
            stmt = stmt.where(Menu.menu_name.like(f"%{menu_name}%"))
        # 4. 按排序字段升序，保证前端展示顺序稳定
        stmt = stmt.order_by(Menu.menu_sort)
        result = await db.execute(stmt)
        # 5. scalars() 取每行第一个实体列（Menu 对象），all() 汇总后转成 list
        return list(result.scalars().all())

    async def select_role_id_by_user_id(self, db: AsyncSession, user_id: int) -> int | None:
        """
        根据用户ID查询角色ID

        :param db: 数据库会话
        :param user_id: 用户ID
        :return: 角色ID；用户未分配角色时返回 None
        """
        # 1. 只 select 需要的单列 role_id，避免加载整行无用字段
        stmt = select(UserRole.role_id).where(UserRole.user_id == user_id)
        result = await db.execute(stmt)
        # 2. scalar_one_or_none() 要求结果至多一行：
        #    若一个用户绑定了多个角色会抛 MultipleResultsFound（当前模型按「一人一角色」设计）
        return result.scalar_one_or_none()

    async def select_menu_list(self, db: AsyncSession, menu_name: str | None, user_id: int) -> list[dict]:
        """
        根据用户ID查询菜单列表

        :param db: 数据库会话
        :param menu_name: 菜单名称关键字
        :param user_id: 用户ID
        :return: 菜单字典列表
        """
        # 1. 先取出用户角色ID，用于判断走「管理员全量」还是「按角色过滤」分支
        role_id = await self.select_role_id_by_user_id(db, user_id)
        if role_id == RoleIdConstants.ADMIN_ROLE_ID:
            # 2. 管理员（role_id=1）不受菜单范围限制，传 None 查询全部菜单
            menus = await self.select_menu_by_user_id(db, None, menu_name)
        else:
            # 3. 普通用户仅查询其角色所关联的菜单
            menus = await self.select_menu_by_user_id(db, user_id, menu_name)
        # 4. 统一转为前端需要的字典格式
        #    注意: 这里返回的是扁平列表，children 恒为空，尚未按 parent_id 组装成树形结构
        return [self._to_schema(menu) for menu in menus]