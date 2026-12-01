from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.role.service import RoleService
from app.modules.user.service import UserService
from app.utils.common import response_success, response_error

role_router = APIRouter(dependencies=[Depends(get_current_user)],tags=["角色"])
role_service = RoleService()
user_service = UserService()

@role_router.get("/list",summary="获取角色列表")
async def get_role_list(db: AsyncSession=Depends(get_db)):
    """
    获取角色列表
    :param db: 数据库会话
    :return: 角色列表
    """
    result = await role_service.select_role_list(db)
    data=[ role_service._to_schema(role) for role in result]
    return response_success(data=data)


