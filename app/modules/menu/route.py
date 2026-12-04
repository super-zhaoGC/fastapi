from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import deps
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.menu.schema import MenuCreateAndUpdate
from app.modules.menu.service import MenuService
from app.utils.common import response_success, handle_data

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

