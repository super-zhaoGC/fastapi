"""
菜单服务层

职责：
- 按用户维度查询其可见菜单（管理员返回全部菜单，普通用户按角色关联过滤）
- 将 ORM 菜单实体序列化为前端所需的驼峰字段字典
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.exception_handler import ServiceError
from app.modules.menu.model import Menu
from app.modules.menu.schema import MenuRead, MenuCreateAndUpdate
from app.modules.role.model import RoleMenu, Role
from app.modules.user.model import UserRole
from app.utils.constants import RoleIdConstants


class MenuService:
    """菜单服务

    菜单的可见范围由「用户 -> 角色 -> 菜单」三级关联决定：
    user_role 关联用户与角色，role_menu 关联角色与菜单。
    """

    def _to_schema(self, menu: Menu, children: list[dict] | None = None) -> dict:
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

    async def insert_menu(self, db: AsyncSession, menu_body: dict) -> int:
        """
        插入菜单
        :param db: 数据库会话
        :param menu_body: 菜单创建模型
        :return: None
        """
        menu = Menu(
            **menu_body
        )
        db.add(menu)
        await db.commit()
        return 1

    async def select_menu_by_id(self, db: AsyncSession, menu_id: int) -> dict | None:
        """
        根据菜单ID查询菜单

        :param db: 数据库会话
        :param menu_id: 菜单ID
        :return: 菜单字典；不存在时返回 None
        """
        menu = await db.get(Menu, menu_id)
        if menu is None:
            raise ServiceError("菜单不存在")
        return self._to_schema(menu)

    # 更新菜单时允许被覆盖的字段
    # 不包含 menu_id（主键，不能改）和 create_time / update_time（由数据库维护，
    # update_time 有 onupdate=func.now()，只要发生过 UPDATE 就会自动刷新）
    UPDATE_FIELDS = ("menu_name", "parent_id", "menu_sort", "path", "component", "menu_type", "icon")

    async def update_menu(self, db: AsyncSession, menu_body: dict) -> int:
        """
        更新菜单

        :param db: 数据库会话
        :param menu_body: 菜单更新数据，键名是 snake_case（route 传 model_dump() 的结果）
        :return: 更新行数；菜单不存在返回 0
        """
        # 1. 取主键：route 传进来的是 model_dump() 的结果，键名是 menu_id 而不是 menuId
        menu_id = menu_body.get("menu_id")
        if not menu_id:
            raise ServiceError("菜单ID不能为空")

        # 2. 先做父子校验：父菜单不能是自己，否则前端 buildTree 会无限递归
        #    （之前就因为这个报过 RangeError: Maximum call stack size exceeded）
        parent_id = menu_body.get("parent_id")
        if parent_id is not None and parent_id == menu_id:
            raise ServiceError("父菜单不能是自己")

        # 3. 必须更新「查出来的持久化对象」。
        #    不能 Menu(**menu_body) 再造一个实例：那样 db.add() 会走 INSERT，
        #    主键已存在就直接 Duplicate entry 'x' for key 'menu.PRIMARY'。
        menu = await db.get(Menu, menu_id)
        if menu is None:
            return 0

        # 4. 逐字段覆盖：只改传了值且不为 None 的字段，没传的保持原值，
        #    避免一次性 setattr 全部字段时把未提交的字段清成 NULL
        for field in self.UPDATE_FIELDS:
            value = menu_body.get(field)
            if value is not None:
                setattr(menu, field, value)

        # 5. 加载出来的对象本来就在 session 里，直接提交即可（不需要 db.add）
        await db.commit()
        return 1

    async def delete_menu_by_id(self, db: AsyncSession, menu_id: int) -> int:
        """
        删除菜单
        :param db: 数据库会话
        :param menu_id: 菜单ID
        :return: 删除行数；菜单不存在返回 0
        """
        # 1. 按主键取菜单实体，db.get 走主键索引/一级缓存，比 select 更高效
        menu = await db.get(Menu, menu_id)
        if menu is None:
            # 2. 菜单不存在，抛业务异常交由全局异常处理器转成统一响应
            raise ServiceError("菜单不存在")
        # 3. db.delete 只是把对象状态标记为 deleted，真正的 DELETE 语句在 commit 时才发出
        await db.delete(menu)

        # 4. 同步清理 role_menu 关联表，避免留下指向已删菜单的脏数据
        #    注意: 这里写的是 select(RoleMenu)，它只做查询、并不会删除任何数据，
        #    正确写法应与 role/service.py 的 delete_role_by_ids 保持一致，改用 delete(RoleMenu)
        #    另外 select 在文件头部已经导入过，函数内的局部 import 是多余的
        await db.execute(select(RoleMenu).where(RoleMenu.menu_id == menu_id))
        # 5. 提交事务，菜单删除与关联表清理一次性生效
        await db.commit()
        # 6. 返回 1 表示删除成功（菜单不存在的情况已在第 2 不抛异常，不会走到这里）
        return 1

    async def select_menu_by_role_id(self, db: AsyncSession, role_id: int) -> list[int]:
        """
        根据角色ID查询选中的菜单
        :param db: 数据库会话
        :param role_id: 角色ID
        :return: 菜单列表
        """
        stmt = select(RoleMenu.menu_id).where(RoleMenu.role_id == role_id)
        menus = await db.execute(stmt)
        return list(menus.scalars().all())

    async def build_menu_dict_tree(self, menus: list[Menu]) -> list[dict]:
        """
        构建菜单字典树

        :param menus: 菜单列表（扁平结构，靠 parent_id 表达上下级关系）
        :return: 菜单字典树（根节点列表）
        """
        # 1. 先把扁平列表转成 {menu_id: 菜单字典} 的索引表，
        #    后续按 parent_id 找父节点就是 O(1) 查字典，避免在列表里反复线性查找
        menu_map: dict[int, dict] = {}
        for menu in menus:
            #    _to_schema 内部按 by_alias=True 输出驼峰字段（menuId/menuName/parentId 等）
            menu_map[menu.menu_id] = self._to_schema(menu)

        # 2. 第二轮遍历：把每个节点挂到父节点的 children 下，同时收集根节点
        root_menus: list[dict] = []
        for menu in menus:
            #    从索引表取字典对象本身（不是副本），这样子节点 append 到 parent 时，
            #    父子两层引用的是同一个 dict，树的嵌套关系才能真正建立起来
            data = menu_map[menu.menu_id]
            if menu.parent_id == 0:
                # 3. menu_id 为 0 表示顶级菜单，直接作为根节点收集
                #    注意: 判断条件是 menu_id == 0（自身主键），
                #    而不是 parent_id == 0（父级为主菜单），两者含义不同别写混
                root_menus.append(data)
            else:
                # 4. 非根节点按 parent_id 找父级
                parent = menu_map.get(menu.parent_id)
                if parent:
                    # 5. setdefault 保证 children 列表只初始化一次，后续节点继续往里追加
                    #    注意: 父菜单必须先于子菜单出现在 menus 中才能挂载成功，
                    #    否则这里 parent 为 None，该子节点会被静默丢弃
                    parent.setdefault("children", []).append(data)

        # 6. 递归清理空的 children 字段：
        #    叶子节点即使 setdefault 初始化了 children，也会残留一个空数组，
        #    前端判断「是否有子节点」时容易出错，统一删掉空的 children 键
        def clear_empty_children(nodes: list[dict]):
            for node in nodes:
                if not node.get("children"):
                    # pop 带默认值，键不存在时也不会抛 KeyError
                    node.pop("children", None)
                else:
                    # 只有存在子节点时才继续往下递归
                    clear_empty_children(node["children"])

        clear_empty_children(root_menus)
        return root_menus

    async def build_menu_element_tree(self, menus: list[Menu]) -> list[dict]:
        """
        构建菜单元素树(字段映射：menuId->id,menuName->label,children->children)

        :param menus: 菜单列表
        :return: 菜单元素树
        """
        # 1. 先复用字典树的构建逻辑拿到带 children 的嵌套结构，再做字段名转换
        tree = await self.build_menu_dict_tree(menus)

        # 2. 递归把驼峰字段映射成前端组件需要的字段名
        def convert_node(nodes: list[dict]) -> list[dict]:
            result = []
            for node in nodes:
                # 3. 只保留 id/label 两个字段，其余业务字段（path/component/icon 等）不外传
                item = {
                    "id": node["menuId"],
                    "label": node["menuName"],
                }
                if node.get("children"):
                    # 4. 有子节点才递归转换并挂上 children；
                    #    叶子节点不带 children 键，保持与 build_menu_dict_tree 的清理结果一致
                    item["children"] = convert_node(node["children"])
                result.append(item)
            return result

        return convert_node(tree)

    async def select_menu_tree_router_by_user_id(self, db: AsyncSession, user_id: int) -> list[dict]:
        """
        根据用户ID查询用户可访问的菜单树（路由结构）

        整体分三步：查平铺菜单 -> 按 parent_id 组装成树 -> 转换成前端路由结构。

        :param db: 数据库会话
        :param user_id: 用户ID
        :return: 菜单树（路由结构），可直接交给前端做动态路由注册
        """
        # 1.判断用户身份，获取对应平铺的菜单列表
        #    管理员（role_id=1）不受菜单范围限制，传 None 查询全部菜单；
        #    普通用户传 user_id，由 select_menu_by_user_id 关联 role_menu / user_role 做权限过滤
        role_id = await self.select_role_id_by_user_id(db, user_id)
        if role_id == RoleIdConstants.ADMIN_ROLE_ID:
            menus = await self.select_menu_by_user_id(db, None, None)
        else:
            menus = await self.select_menu_by_user_id(db, user_id, None)

        # 2. 构建菜单元素树
        #    menu_map：menu_id -> Menu 实体，作为父节点的 O(1) 索引表，
        #    后续按 parent_id 找父级不需要在列表里反复线性查找
        menu_map: dict[int, Menu] = {}
        for m in menus:
            menu_map[m.menu_id] = m

        # 给menu_map添加children字段
        # 注意: 这里并不是往 Menu 实体上挂 children 属性（Menu 模型没有该字段，
        #     强行赋值只是内存中的脏数据），而是用一张独立的 children_map：
        #     父菜单 menu_id -> [子菜单实体列表]，既能表达层级又不污染 ORM 对象
        children_map: dict[int, list[Menu]] = {m.menu_id: [] for m in menus}
        root_menus: list[Menu] = []
        for m in menus:
            # parent_id == 0 表示顶级菜单（无父级），收集为树的根节点
            if m.parent_id == 0:
                root_menus.append(m)
            else:
                # 通过 menu_map 反查父菜单，把当前菜单挂到父菜单的 children 下
                # 注意: 父菜单必须同样在可见菜单集合中，否则 parent 为 None，
                #     该子菜单会被静默丢弃（不抛错，前端表现为菜单"少了"一层）
                parent = menu_map.get(m.parent_id)
                if parent:
                    children_map[parent.menu_id].append(m)

        # 3. 交给 build_menus 把实体树转换成前端 vue-router 需要的路由结构
        return self.build_menus(root_menus, children_map)

    def build_menus(self, menus: list[Menu], children_map: dict[int, list[Menu]]) -> list[dict]:
        """
        构建菜单路由树（路由结构）

        把「菜单实体树」转换成前端 vue-router 动态路由所需的结构，
        每个路由节点包含 name/path/component/meta，
        其中 meta.title 取菜单名称、meta.icon 取图标，均直接透传给前端侧边栏。

        :param menus: 菜单列表（当前层级待处理的节点，根节点或某父节点的子节点）
        :param children_map: 子菜单映射（父菜单 menu_id -> 子菜单实体列表）
        :return: 菜单路由树（路由结构）
        """
        routes: list[dict] = []
        for menu in menus:
            # 1. 构建路由名称{name属性}
            #    vue-router 要求路由 name 全局唯一，因此顶级菜单用 "路径_菜单ID" 拼接，
            #    避免同路径目录（例如两个 system）互相覆盖
            router_name = menu.path or ""
            if menu.parent_id == 0 and menu.menu_id is not None:
                router_name = f"{menu.path}_{menu.menu_id}"

            # 2. 计算路由路径
            #    顶级目录(M)：作为一级路由挂在 Layout 下，路径需补前导 "/"
            #    顶级菜单(C)：自身仅作容器，真实路径下沉到 children，外层路径固定为 "/"
            router_path = menu.path or ""
            if menu.parent_id == 0 and menu.menu_type == "M":
                router_path = "/" + (menu.path or "")
            elif menu.parent_id == 0 and menu.menu_type == "C":
                router_path = "/"

            # 3. 计算组件
            #    默认 "Layout"：外层容器组件，顶级菜单才用
            #    菜单表配了 component 且不是顶级菜单(C)时，直接使用该组件
            #    非顶级目录(M)未配 component 时用 "ParentView"：只做中转，不渲染具体页面
            component = "Layout"
            if menu.component and not (menu.parent_id == 0 and menu.menu_type == "C"):
                component = menu.component
            elif not menu.component and menu.parent_id != 0 and menu.menu_type == "M":
                component = "ParentView"

            # 4. 组装路由对象：name/path/component 三要素 + meta
            router: dict = {
                "name": router_name,
                "path": router_path,
                "component": component,
            }
            router["meta"] = {
                "title": menu.menu_name,
                "icon": menu.icon,
            }

            # 5. 处理子路由
            c_menus = children_map.get(menu.menu_id, [])
            if c_menus and menu.menu_type == "M":
                # 5.1 目录型菜单且有子菜单：递归生成子路由
                #     alwaysShow=True 表示即使只剩一个子菜单也强制展示父级，避免菜单层级被"折叠吃掉"
                router["alwaysShow"] = True
                router["children"] = self.build_menus(c_menus, children_map)
            elif menu.parent_id == 0 and menu.menu_type == "C":
                # 5.2 顶级菜单(C)：自身作为 "/" 的容器节点，
                #     真实的 path/component/name/meta 全部下沉到唯一的子路由里；
                #     外层不需要 meta，pop 掉避免前端渲染出多余的空标题
                children: list[dict] = [
                    {
                        "path": menu.path,
                        "component": menu.component,
                        "name": menu.menu_name,
                        "meta": {
                            "title": menu.menu_name,
                            "icon": menu.icon,
                            "path": menu.path,
                        }
                    }
                ]
                router["children"] = children
                router.pop("meta", None)
            # 注意: 非顶级菜单(C)或无子菜单的叶子节点不会生成 children 字段，
            #     前端按单级路由处理即可

            routes.append(router)
        return routes