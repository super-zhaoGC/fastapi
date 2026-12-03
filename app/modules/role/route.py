from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.role.schema import RoleAddOrUpdate
from app.modules.role.service import RoleService
from app.modules.user.service import UserService
from app.utils import page_utils
from app.utils.common import response_success, response_error, handle_data

role_router = APIRouter(dependencies=[Depends(get_current_user)], tags=["角色"])
role_service = RoleService()
user_service = UserService()


@role_router.get("/list", summary="获取角色列表")
async def get_role_list(db: AsyncSession = Depends(get_db)):
    """
    获取角色列表
    :param db: 数据库会话
    :return: 角色列表
    """
    data = await role_service.select_role_list(db)
    return response_success(data=data)


@role_router.get("/page", summary="分页查询角色列表")
async def get_role_page(page_num: int | None = Query(default=None, alias="pageNum"),  # 前端传 pageNum
                        page_size: int | None = Query(default=None, alias="pageSize"),  # 前端传 pageSize
                        role_name: str | None = Query(default=None, alias="roleName"),  # 前端传 roleName，为空则不过滤
                        db: AsyncSession = Depends(get_db)):  # 由依赖注入获取数据库会话
    """
    分页查询角色列表
    :param page_num: 页码，从1开始；无效值由 start_page 兜底为 1
    :param page_size: 每页数量；无效值由 start_page 兜底为 10
    :param role_name: 角色名称，为空则不过滤
    :param db: 数据库会话
    :return: 分页表格数据，包含 total 总数与 rows 当前页数据
    """
    # 1. 归一化分页参数：传入 None、0 或负数时自动回退为 页码=1、每页=10，
    #    避免 offset 计算出负数导致数据库报错
    page_num, page_size = page_utils.start_page(page_num, page_size)
    # 2. 调用服务层分页查询，返回 (当前页数据, 总记录数)
    result = await role_service.select_role_page(page_num, page_size, role_name, db)
    # 3. 解包元组，分别取出列表数据与总记录数
    data, total = result
    # 4. 包装成前端表格组件约定的结构：{'total': 总数, 'rows': 数据, 'code': 200, 'msg': ...}
    return page_utils.get_data_table(data, total)

@role_router.get("/detail/{role_id}", summary="根据角色ID查询角色详情")
async def get_role_detail(role_id: int, db: AsyncSession = Depends(get_db)):
    """
    根据角色ID查询角色详情
    :param role_id: 角色ID
    :param db: 数据库会话
    :return: 角色详情
    """
    role=await role_service.select_role_by_role_id(db,role_id)
    if not role:
        return response_error(msg="角色不存在")
    return response_success(data=role)

@role_router.post("/insert", summary="插入角色记录")
async def insert_role(role_data: RoleAddOrUpdate, db: AsyncSession = Depends(get_db)):
    """
    插入角色记录
    :param role_data: 角色数据字典，包含 role_name, role_sort, menu_ids
    :param db: 数据库会话
    :return: 是否插入成功
    """
    # model_dump() 输出 snake_case 键（role_name/role_sort/menu_ids），与 service 层读取一致
    result=await role_service.insert_role(db,role_data.model_dump())
    return handle_data(result)

@role_router.put("/update", summary="更新角色记录")
async def update_role(role_data: RoleAddOrUpdate, db: AsyncSession = Depends(get_db)):
    """
    更新角色记录
    :param role_data: 角色数据字典，包含 role_id, role_name, role_sort, menu_ids
    :param db: 数据库会话
    :return: 是否更新成功
    """
    result=await role_service.update_role(db,role_data.model_dump())
    return handle_data(result)

@role_router.delete("/delete/{role_ids}", summary="删除角色记录")
async def delete_role(role_ids: str, db: AsyncSession = Depends(get_db)):
    """
    删除角色记录
    :param role_ids: 角色ID列表，多个用英文逗号分隔，例如 1 或 1,2。路径参数只能是标量类型，
                     不能直接声明为 list[int]（FastAPI 会在注册路由时报 Path params must be of one of the supported types）
    :param db: 数据库会话
    :return: 是否删除成功
    """
    # 与 user 模块 /delete/{ids} 保持一致的写法：路径里用逗号分隔的字符串，再转成 int 列表
    try:
        ids = [int(i) for i in role_ids.split(",") if i.strip()]
    except ValueError:
        return response_error(msg="角色ID格式错误，应为数字或逗号分隔的数字")
    if not ids:
        return response_error(msg="角色ID不能为空")
    result=await role_service.delete_role_by_ids(db,ids)
    return handle_data(result)
