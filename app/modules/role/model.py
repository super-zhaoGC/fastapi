from sqlalchemy import BigInteger, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base_model import BaseModel


class Role(BaseModel):
    """角色模型"""
    __tablename__="role"
    role_id:Mapped[int]=mapped_column(BigInteger,primary_key=True,autoincrement=True,comment="角色ID")
    role_name:Mapped[str]=mapped_column(String(255),nullable=False,comment="角色名称")
    role_sort:Mapped[int]=mapped_column(Integer,nullable=False,comment="显示排序")