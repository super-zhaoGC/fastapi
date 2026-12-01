"""
用户服务层
"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exception_handler import ServiceError
from app.modules.role.model import Role
from app.modules.user.model import User, UserRole
from app.modules.user.schema import UserSchema
from sqlalchemy import select, delete, func

from app.utils.security_utils import encrypt_password


class UserService:
    # def __init__(self,db: AsyncSession):
    #     self.db = db

    def _to_schema(self, user: User, role_id: int | None = None, role_name: str | None = None,
                   with_password: bool = False) -> dict:
        """
        将 ORM 用户实体序列化为接口返回的 JSON 字典

        1. 先通过 Pydantic 将 ORM 实体校验并转换为 UserSchema 实例
        2. 再序列化为字典: 按字段别名输出键名(如 userId/createTime)，并将
           create_time 格式化为 "YYYY-MM-DD HH:MM:SS"

        安全约定: 默认 **不返回** password 字段（密码哈希绝不能下发给前端）。
        只有确实需要校验密码的内部调用（登录、修改密码）才显式传 with_password=True。

        :param user: ORM 用户实体对象
        :param role_id: 角色ID（可选），用于补充用户角色信息
        :param role_name: 角色名称（可选），用于补充用户角色信息
        :param with_password: 是否在返回字典中保留 password 哈希（默认 False）
        :return: 符合接口规范的字典格式
        """
        schema = UserSchema.model_validate(user)
        # model_copy 会返回新对象，必须重新赋值，否则 role_id/role_name 的补充不会生效
        schema = schema.model_copy(update={"role_id": role_id, "role_name": role_name})
        data = schema.model_dump(by_alias=True)
        if not with_password:
            data.pop("password", None)
        return data

    async def select_user_by_user_name(self, db: AsyncSession, user_name: str,
                                       with_password: bool = False) -> dict | None:
        """
        根据用户名查询用户

        :param with_password: 是否需要 password 哈希（登录校验时才传 True）
        """
        statement = select(User).where(User.user_name == user_name)
        result = await db.execute(statement)
        user = result.scalar_one_or_none()
        if user is None:
            return None
        return self._to_schema(user, with_password=with_password)

    async def select_user_by_user_id(self, user_id: int, db: AsyncSession,
                                     with_password: bool = True) -> dict | None:
        """
        通过用户ID查询用户信息

        参数:
            user_id: 用户ID
            db: 数据库会话
            with_password: 是否需要 password 哈希（修改密码校验时才传 True）

        返回:
            用户信息字典，如果不存在则返回None
        """
        stmt = (
            select(User, UserRole.role_id, Role.role_name)
            .outerjoin(UserRole, User.user_id == UserRole.user_id)
            .outerjoin(Role, UserRole.role_id == Role.role_id)
            .where(User.user_id == user_id)
        )
        result = await db.execute(stmt)
        row = result.first()
        if row is None:  # 判断用户是否存在
            raise ServiceError("用户不存在")
            # return None
        return self._to_schema(row[0], row[1], row[2], with_password=with_password)  # 存在则序列化为字典并返回

    async def register_user(self, register_data: dict, db: AsyncSession) -> int:
        """
        注册新用户

        Args:
            register_data: 包含注册信息的字典
                - user_name: 用户名，用于登录系统
                - password: 密码，将被加密存储
            db: 数据库会话对象，用于执行数据库操作

        Returns:
            int: 注册成功返回1

        Raises:
            ServiceError: 当用户名已存在时抛出
        """
        # 第一步：校验用户名是否已被注册
        # 从请求数据中提取用户名，若为空则默认为空字符串
        user_name = register_data.get("userName") or ""
        # 调用用户查询方法，检查该用户名是否已存在
        existing = await self.select_user_by_user_name(db, user_name)
        if existing is not None:
            # 用户名已存在，抛出业务异常提示用户
            raise ServiceError("用户名已存在")

        # 第二步：创建新用户并分配默认角色
        # 使用加密函数对密码进行加密处理，确保密码安全存储
        user = User(
            user_name=user_name,
            password=encrypt_password(register_data.get("password") or ""),
        )
        # 将新用户对象添加到数据库会话，此时还未提交到数据库
        db.add(user)
        # 执行flush操作，将用户信息刷新到数据库，获取用户ID等自增字段
        await db.flush()

        # 导入角色ID常量，为新用户分配默认用户角色
        from app.utils.constants import RoleIdConstants
        # 创建用户角色关联记录，将用户与默认角色进行绑定
        db.add(UserRole(
            user_id=user.user_id,
            role_id=RoleIdConstants.USER_ROLE_ID,
        ))

        # 提交事务，将用户信息和角色关联信息一起持久化到数据库
        await db.commit()
        # 返回1表示注册成功
        return 1

    async def update_user_avatar(self, user_id: int, db: AsyncSession, avatar: str) -> int:
        """
        更新用户头像
        :param self:
        :param user_id: 用户ID
        :param db: 数据库会话对象
        :param avatar: 头像URL
        :return: 更新成功返回1，否则返回0
        """
        user = await db.get(User, user_id)
        if user is None:
            return 0
        user.avatar = avatar
        await db.commit()
        return 1

    async def update_profile(self, user_id: int, user_name: str | None, sex: int | None, db: AsyncSession) -> int:
        """
        更新用户个人信息
        :param user_id: 用户ID
        :param user_name: 用户名
        :param sex: 用户性别
        :param db: 数据库会话对象
        :return: 更新成功返回1，否则返回0
        """
        # 根据用户ID从数据库查询用户对象
        user = await db.get(User, user_id)
        # 若用户不存在，则返回0表示更新失败
        if user is None:
            return 0

        # 仅在提供用户名时更新用户名字段
        if user_name:
            user.user_name = user_name

        # 仅在提供性别值时更新性别字段（注意：sex为0也视为有效值）
        if sex is not None:
            user.sex = sex

        # 提交事务以保存所有更新
        await db.commit()
        return 1

    async def update_password(self, user_id: int, password: str, db: AsyncSession) -> int:
        """
        更新用户密码
        :param user_id: 用户ID
        :param password: 新密码
        :param db: 数据库会话对象
        :return: 更新成功返回1，否则返回0
        """
        user = await db.get(User, user_id)
        if user:
            user.password = encrypt_password(password)
            await db.commit()
            return 1
        return 0

    async def select_user_list(self, page_num: int, page_size: int, user_name: str | None, db: AsyncSession) -> tuple[
        list[dict], int]:
        """
        分页查询用户列表，支持按用户名模糊搜索

        Args:
            page_num: 页码，从1开始，用于计算分页偏移量
            page_size: 每页记录数，用于限制返回的记录数量
            user_name: 用户名搜索关键字，支持模糊匹配，传None则不进行搜索过滤
            db: 异步数据库会话对象，用于执行数据库查询操作

        Returns:
            tuple[list[dict], int]: 
                - list[dict]: 用户信息字典列表，每个字典包含用户基本信息及关联的角色信息
                - int: 符合查询条件的总记录数，用于前端分页显示
        """
        # 第一步：构建基础查询语句
        # 使用select查询User表，并同时关联查询UserRole和Role表获取角色信息
        # outerjoin（左外连接）确保即使用户没有分配角色也能被查询出来
        stmt = (
            select(User, UserRole.role_id, Role.role_name)
            .outerjoin(UserRole, User.user_id == UserRole.user_id)
            .outerjoin(Role, UserRole.role_id == Role.role_id)
        )

        # 第二步：添加用户名模糊搜索条件
        # 当user_name不为None且不为空字符串时，添加LIKE模糊查询
        # 使用%通配符实现中间匹配，如传入"张"可匹配"张三"、"张经理"等
        if user_name:
            stmt = stmt.where(User.user_name.like(f"%{user_name}%"))

        # 第三步：查询符合条件的总记录数
        # 将原始查询语句包装为子查询，然后使用func.count()统计总行数
        # .scalar()执行标量查询返回单个值，or 0处理count结果为None的情况
        count_stmt = select(func.count()).select_from(stmt.subquery())
        # 注意: 必须先 await 拿到 Result 再调 .scalar()。
        # 写成 await db.execute(count_stmt).scalar() 会先在 coroutine 上取 .scalar 属性，
        # 直接抛 AttributeError: 'coroutine' object has no attribute 'scalar'
        count_result = await db.execute(count_stmt)
        total = count_result.scalar() or 0

        # 第四步：添加分页和排序条件并执行查询
        # order_by: 按user_id升序排列，保证分页结果稳定一致
        # offset: 计算偏移量 (page_num - 1) * page_size，page_num=1时偏移量为0
        # limit: 限制每页返回的记录数
        stmt = stmt.order_by(User.user_id).offset((page_num - 1) * page_size).limit(page_size)
        # 同理: 先 await 得到 Result, 再 .all()
        rows_result = await db.execute(stmt)
        rows = rows_result.all()

        # 第五步：处理查询结果
        # rows是包含User对象、role_id和role_name的元组列表
        # 遍历每一行数据，调用_to_schema方法将ORM实体转换为符合接口规范的字典格式
        data = [self._to_schema(row[0], row[1], row[2]) for row in rows]

        # 返回用户数据列表和总记录数，供调用方进行分页渲染
        return data, total

    async def insert_user(self, user_data: dict, db: AsyncSession) -> int:
        """
        新增用户
        :param user_data: 用户数据字典，包含用户名、密码、性别等字段
        :param db: 异步数据库会话对象
        :return: 新增成功返回1，否则返回0
        """
        # 将用户输入的明文密码进行加密处理，确保密码安全存储
        password = encrypt_password(user_data.get("password") or "")
        user_name = user_data.get("user_name") or ""
        user = await self.select_user_by_user_name(db, user_name)
        if user:
            raise ServiceError("用户名已存在")

        # 构建用户实体对象，映射到数据库users表
        user = User(
            user_name=user_data.get("user_name") or "",
            password=password,
            sex=user_data.get("sex"),
        )
        # 将用户实体添加到数据库会话，此时尚未提交到数据库
        db.add(user)
        # 执行flush操作将用户数据写入数据库，获取自增主键user_id
        await db.flush()

        # 提取用户角色ID，若存在则创建用户与角色的关联关系
        # 注意: 这里读的是 snake_case（routes 传的是 model_dump() 的结果），
        # 之前写 get("roleId") 会永远取到 None，角色绑定静默失效
        role_id = user_data.get("role_id")
        if role_id:
            # 构建用户角色关联实体并添加到会话
            db.add(UserRole(user_id=user.user_id, role_id=role_id))
        # 提交事务，将用户及关联角色一并写入数据库
        await db.commit()
        return 1

    async def update_user(self, user_data: dict, db: AsyncSession) -> int:
        """
        更新用户信息
        :param user_data: 用户数据字典，包含用户ID、用户名、密码、性别等字段
        :param db: 异步数据库会话对象
        :return: 更新成功返回1，否则返回0
        """

        user_id = user_data.get("user_id")
        user = await db.get(User, user_id)
        if not user:
            raise ServiceError("用户不存在")
        if user_data.get("user_name"):
            user.user_name = user_data.get("user_name") or ""
        if user_data.get("password") and user_data.get("password") != user.password:
            user.password = encrypt_password(user_data.get("password") or "")
        if user_data.get("sex") is not None:
            user.sex = user_data.get("sex")
        stmt = delete(UserRole).where(UserRole.user_id == user_id)
        await db.execute(stmt)

        role_id = user_data.get("role_id")
        if role_id:
            db.add(UserRole(user_id=user.user_id, role_id=role_id))

        await db.commit()
        return 1

    async def deleteBatch_users(self,ids:list[int],db:AsyncSession)->int:
        """
        批量删除用户
        :param ids: 用户ID列表
        :param db: 异步数据库会话对象
        :return: 删除成功返回1，否则返回0
        """
        stmt=select(User).where(User.user_id.in_(ids))
        users=await db.execute(stmt)
        users=users.scalars().all()
        for user in users:
            await db.delete(user)

        await db.execute(delete(UserRole).where(UserRole.user_id.in_(ids)))
        await db.commit()
        return 1



