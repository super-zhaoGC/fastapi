from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import deps
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.menu.schema import MenuCreateAndUpdate
from app.modules.menu.service import MenuService
from app.utils.common import response_success, handle_data
from app.utils.security_utils import get_user_id

menu_router = APIRouter(dependencies=[Depends(get_current_user)], tags=["菜单"])

menu_service = MenuService()


@menu_router.get("/list")
async def get_list(menu_name: str | None = Query(default=None, alias="menuName"),
                   current_user: dict = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """
    获取菜单列表
    :param menu_name: 菜单名称
    :param current_user: 当前用户
    :param db: 数据库会话
    :return: 菜单列表
    """
    user_id = current_user.get("user_id")
    menu_list = await menu_service.select_menu_list(db, menu_name, user_id)
    return response_success(data=menu_list)


@menu_router.post("/insert")
async def insert_menu(menu_body: MenuCreateAndUpdate, db: AsyncSession = Depends(get_db)):
    """
    插入菜单
    :param db: 数据库会话
    :param menu_body: 菜单创建模型
    :return: 插入结果
    """
    # 注意: 这里必须用 model_dump()（字段名 = snake_case），不能加 by_alias=True。
    # MenuCreateAndUpdate 的别名是给前端看的驼峰（menuId/menuName），
    # 而 Menu 是 SQLAlchemy 模型，只认 menu_id/menu_name 这些属性名；
    # 传驼峰进去会抛 TypeError: 'menuId' is an invalid keyword argument for Menu。
    result = await menu_service.insert_menu(db, menu_body.model_dump())
    return handle_data(result)


@menu_router.get("/byMenuId/{menu_id}")
async def get_menu_by_id(menu_id: int, db: AsyncSession = Depends(get_db)):
    """
    根据菜单ID查询菜单
    :param menu_id: 菜单ID
    :param db: 数据库会话
    :return: 菜单字典；不存在时返回 None
    """
    menu = await menu_service.select_menu_by_id(db, menu_id)
    return response_success(data=menu)


@menu_router.put("/update")
async def update_menu(menu_body: MenuCreateAndUpdate, db: AsyncSession = Depends(get_db)):
    """
    更新菜单
    :param db: 数据库会话
    :param menu_body: 菜单更新模型
    :return: 更新结果
    """
    # exclude_unset=True: 只把前端真正提交上来的字段放进字典，
    # 没提交的字段不会以 None 的形式混进来，service 层才能做「部分更新」
    result = await menu_service.update_menu(db, menu_body.model_dump(exclude_unset=True))
    return handle_data(result)


@menu_router.delete("/delete/{menu_id}")
async def delete_menu(menu_id: int, db: AsyncSession = Depends(get_db)):
    """
    删除菜单
    :param menu_id: 菜单ID
    :param db: 数据库会话
    :return: 删除结果
    """
    result = await menu_service.delete_menu_by_id(db, menu_id)
    return handle_data(result)


@menu_router.get("/tree")
async def get_menu_tree(db: AsyncSession = Depends(get_db)):
    """
    获取菜单元素树

    :param db: 数据库会话
    :return: 菜单元素树
    """
    # 1. 查全部菜单，第二个参数（user_id）传 None 表示不按用户过滤
    #    菜单树是「菜单管理」用的完整结构，不受当前登录用户可见范围限制
    menus = await menu_service.select_menu_by_user_id(db, None, None)
    # 2. 扁平的菜单列表转成嵌套的元素树（id/label/children），前端树组件直接消费
    #    注意: data 为 None 时 response_success 不会输出 data 字段，这里树不会是 None
    return response_success(data=await menu_service.build_menu_element_tree(menus))


@menu_router.get("/roleSelectTree/{role_id}")
async def get_role_menu_tree(role_id: int, db: AsyncSession = Depends(get_db)):
    """
    获取角色菜单元素树

    :param role_id: 角色ID
    :param db: 数据库会话
    :return: 角色菜单元素树
    """
    # 1. 菜单树取全量，与 /tree 接口保持一致（角色分配菜单时需要看到所有菜单）
    menus = await menu_service.select_menu_by_user_id(db, None, None)
    tree = await menu_service.build_menu_element_tree(menus)
    # 2. 再单独查该角色已勾选的菜单ID列表
    #    注意: select_menu_by_role_id 走的是 role_menu 关联表，与上面的菜单全量查询互不依赖
    checked_ids = await menu_service.select_menu_by_role_id(db, role_id)
    # 3. 返回两个顶层字段：
    #    checked_ids 是已勾选的ID数组（用于前端回显选中状态），menus 是完整菜单树（用于渲染节点）
    #    这里没用 data，而是通过 **extra 平铺到顶层，键名直接就是 checkedIds / menus
    return response_success(checkedIds=checked_ids, menus=tree)


@menu_router.get("/getRouters")
async def get_routers(db: AsyncSession = Depends(get_db), current_user: dict = Depends(get_current_user)):
    """
    获取用户路由
    :param db: 数据库会话
    :param current_user: 当前用户
    :return: 用户路由
    """
    user_id = get_user_id(current_user)
    routers = await menu_service.select_menu_tree_router_by_user_id(db, user_id)
    return response_success(data=routers)
