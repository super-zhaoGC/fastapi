from sqlalchemy import BigInteger, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base_model import BaseModel


class Role(BaseModel):
    """角色模型"""
    __tablename__="role"
    role_id:Mapped[int]=mapped_column(BigInteger,primary_key=True,autoincrement=True,comment="角色ID")
    role_name:Mapped[str]=mapped_column(String(255),nullable=False,comment="角色名称")
    role_sort:Mapped[int]=mapped_column(Integer,nullable=False,comment="显示排序")

class RoleMenu(BaseModel):
    """
    角色菜单关联模型
    """
    __tablename__="role_menu"
    # 联合主键的两列都必须是 autoincrement=False：
    # 否则 SQLAlchemy 会认为多列同时自增，生成建表 SQL 时直接抛
    # ArgumentError: Only one Column may be marked autoincrement=True
    role_id:Mapped[int]=mapped_column(BigInteger,primary_key=True,autoincrement=False,comment="角色ID")
    menu_id:Mapped[int]=mapped_column(BigInteger,primary_key=True,autoincrement=False,comment="菜单ID")
