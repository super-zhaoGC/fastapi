import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.user.model import UserRole
from app.modules.user.schema import UpdateProfile, UpdatePassword, AddOrUpdateUser
from app.modules.user.service import UserService
from app.utils import page_utils
from app.utils.common import response_error, response_success, handle_data
from app.utils.security_utils import get_user_id, check_password

#dependencies=[Depends(get_current_user)] 表示所有路由都需要先验证当前用户是否登录
user_router = APIRouter(dependencies=[Depends(get_current_user)],tags=["用户"])
user_service = UserService()

@user_router.post("/profile/avatar", summary="更新用户头像")
async def avatar(file: UploadFile = File(...), current_user: dict = Depends(get_current_user),
                 db: AsyncSession = Depends(get_db)):
    """
    更新用户头像
    """
    # 1. 校验上传文件是否为空
    if file is None or not file.filename:
        return response_error("上传文件失败，请重新上传")
    # 2. 获取当前登录用户的ID
    # user_id = current_user.get("userId")
    user_id = get_user_id(current_user)

    # 3. 准备存放头像的文件夹
    upload_dir = Path(settings.fast_profile + "/avatar")
    upload_dir.mkdir(parents=True, exist_ok=True)

    # 为上传的文件生成唯一的文件名
    original_filename = file.filename
    extension = ""
    if "." in original_filename:
        extension = original_filename[original_filename.rfind("."):]

    unique_filename = uuid.uuid4().hex + extension

    # 4. 保存上传的文件到指定路径
    file_path = upload_dir / unique_filename
    content = await file.read()
    file_path.write_bytes(content)
    # 5. 构建头像URL
    avatar_url = f"/profile/avatar/{unique_filename}"

    # update_user_avatar 是 async 方法，必须 await：
    # 不 await 得到的是 coroutine 对象，和 int 比较会抛 TypeError，
    # 同时触发 "coroutine was never awaited" 的 RuntimeWarning。
    updated = await user_service.update_user_avatar(user_id, db, avatar_url)
    if updated > 0:
        return response_success(imgUrl=avatar_url)

    return response_error("更新用户头像失败")


@user_router.put("/profile", summary="更新用户个人信息")
async def update_profile(profile_data: UpdateProfile, current_user: dict = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    """
    更新用户个人信息
    :param profile_data: 更新个人信息的请求体
    :param current_user: 当前登录用户信息
    :param db: 数据库会话
    :return:
    """
    user_id = get_user_id(current_user)
    return handle_data(await user_service.update_profile(user_id, profile_data.user_name, profile_data.sex, db))


@user_router.put("/updatePwd", summary="更新用户密码")
async def update_password(update_pwd_data: UpdatePassword, current_user: dict = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    """
    更新用户密码
    :param update_pwd_data: 更新密码的请求体
    :param current_user: 当前登录用户信息
    :param db: 数据库会话
    :return: 更新成功返回1，否则返回0
    """

    old_pwd = update_pwd_data.old_password
    new_pwd = update_pwd_data.new_password

    user_id = get_user_id(current_user)
    # with_password=True: 下面要用旧密码哈希做校验，默认序列化不会返回 password
    user = await user_service.select_user_by_user_id(user_id, db, with_password=True)

    password = (user or {}).get("password") or ""

    if check_password(new_pwd, password):
        return response_error("新密码不能与旧密码相同")
    if not check_password(old_pwd, password):
        return response_error("旧密码错误")

    if await user_service.update_password(user_id, new_pwd, db) > 0:
        return response_success()
    return response_error("更新密码失败，请稍后重试")


@user_router.get("/selectUserList", summary="查询用户列表")
async def select_user_list(
        page_num: int | None = Query(default=None, alias="pageNum"),
        page_size: int | None = Query(default=None, alias="pageSize"),
        user_name: str | None = Query(default=None, alias="userName"),
        db: AsyncSession = Depends(get_db)
):
    """
    查询用户列表
    :param page_num: 页码
    :param page_size: 每页数量
    :param user_name: 用户名
    :param db: 数据库会话
    :return: 用户列表
    """
    page_num, page_size = page_utils.start_page(page_num, page_size)
    data, total = await user_service.select_user_list(page_num, page_size, user_name, db)
    return page_utils.get_data_table(data, total)


@user_router.post("/insert", summary="新增用户")
async def add_user(user_data: AddOrUpdateUser, db: AsyncSession = Depends(get_db)):
    """
    新增用户
    :param user_data: 新增用户信息（请求体用 Pydantic 模型接，不能用 ORM 的 User）
    :param db: 数据库会话
    :return: 新增成功返回1，否则返回0
    """

    # model_dump() 输出 snake_case 键，与 service 层读取的字段名保持一致
    return handle_data(await user_service.insert_user(user_data.model_dump(), db))


@user_router.get("/byUserId/{user_id}", summary="根据用户ID查询用户信息")
async def select_user_by_user_id(user_id: int, db: AsyncSession = Depends(get_db)):
    """
    根据用户ID查询用户信息
    :param user_id: 用户ID
    :param db: 数据库会话
    :return: 用户信息字典，如果不存在则返回None
    """
    user = await user_service.select_user_by_user_id(user_id, db, with_password=True)
    return response_success(data=user)

@user_router.put("/update", summary="更新用户信息")
async def update_user(user_data: AddOrUpdateUser, current_user: dict = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """
    更新用户信息
    :param user_data: 更新用户信息（请求体用 Pydantic 模型接，不能用 ORM 的 User）
    :param db: 数据库会话
    :return: 更新成功返回1，否则返回0
    """
    current_user_id = current_user.get("userId")
    user = await user_service.select_user_by_user_id(current_user_id, db, with_password=True)
    role_id = user.get("roleId")
    if role_id != 1:
        return response_error("只有管理员才能更新用户信息")
    return handle_data(await user_service.update_user(user_data.model_dump(), db))

@user_router.delete("/delete/{ids}", summary="批量删除用户")
async def delete_batch_users(ids: str, current_user: dict = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """
    批量删除用户
    :param ids: 用户ID列表，多个用英文逗号分隔，例如 9 或 9,10
    :param current_user: 当前登录用户信息
    :param db: 数据库会话
    :return: 删除成功返回1，否则返回0
    """
    current_user_id=current_user.get("userId")
    user = await user_service.select_user_by_user_id(current_user_id, db, with_password=True)
    role_id=user.get("roleId")
    if role_id!=1:
        return response_error("只有管理员才能删除用户")
    if str(current_user_id) in ids.split(","):
        return response_error("不能删除自己")
    # 注意: 路径原来是 "detele"（拼写错误），导致前端请求 /delete/9 直接 404
    ids = [int(i) for i in ids.split(",") if i.strip()]
    return handle_data(await user_service.deleteBatch_users(ids, db))
