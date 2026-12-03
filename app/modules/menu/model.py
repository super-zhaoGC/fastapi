from sqlalchemy import BigInteger, String, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base_model import BaseModel


class Menu(BaseModel):
    """菜单模型"""
    __tablename__ = "menu"

    menu_id:Mapped[int]=mapped_column(BigInteger,primary_key=True,autoincrement=True,comment="菜单ID")
    menu_name:Mapped[str]=mapped_column(String(255),nullable=False,comment="菜单名称")
    parent_id:Mapped[int]=mapped_column(Integer,nullable=False,server_default="0",comment="父菜单ID")
    menu_sort:Mapped[int]=mapped_column(Integer,nullable=False,server_default="0",comment="菜单排序")
    path:Mapped[str]=mapped_column(String(255),nullable=True,comment="菜单路径")
    component:Mapped[str]=mapped_column(String(255),nullable=True,comment="菜单组件")
    icon:Mapped[str]=mapped_column(String(100),nullable=True,comment="菜单图标")
    menu_type:Mapped[str]=mapped_column(String(10),nullable=False,comment="菜单类型(M目录 C菜单)")
