from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import deps
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.menu.service import MenuService
from app.utils.common import response_success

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
    user_id=current_user.get("user_id")
    menu_list = await menu_service.select_menu_list(db,menu_name,user_id)
    return response_success(data=menu_list)

