from datetime import datetime

from pydantic import BaseModel, Field, field_serializer


class MenuRead(BaseModel):
    """菜单读取模型"""
    model_config = {"populate_by_name": True, "from_attributes": True}
    menu_id: int | None = Field(default=None, alias="menuId")
    menu_name: str | None = Field(default=None, alias="menuName")
    parent_id: int | None = Field(default=None, alias="parentId")
    menu_sort: int | None = Field(default=None, alias="menuSort")

    # 路由地址
    path: str | None = None
    # 组件路径
    component: str | None = None
    # 菜单类型(M目录 C菜单)
    menu_type: str | None = Field(default=None, alias="menuType")
    # 菜单图标
    icon: str | None = None
    create_time: datetime = Field(alias="createTime", description="创建时间")
    update_time: datetime = Field(alias="updateTime", description="更新时间")

    # 注意: 两个时间字段必须写在同一个 @field_serializer 里，或用不同的方法名。
    # 之前两处都叫 serialize_time，第二个会把第一个覆盖掉（Pydantic 会告警
    # "serialize_time overrides an existing @field_serializer"），导致 create_time 没被格式化。
    @field_serializer("create_time", "update_time")
    def serialize_time(self, value: datetime | None):
        """时间格式化: 返回给前端时统一显示为 xxxx-xx-xx xx:xx:xx"""
        if value is None:
            return None
        return value.strftime("%Y-%m-%d %H:%M:%S")


class MenuCreateAndUpdate(BaseModel):
    """菜单创建/更新模型"""
    model_config = {"populate_by_name": True}  # 允许按字段名填充模型
    menu_id: int | None = Field(default=None, alias="menuId")
    menu_name: str | None = Field(default=None, alias="menuName")
    parent_id: int | None = Field(default=None, alias="parentId")
    menu_sort: int | None = Field(default=None, alias="menuSort")

    # 路由地址
    path: str | None = None
    # 组件路径
    component: str | None = None
    # 菜单类型(M目录 C菜单)
    menu_type: str | None = Field(default=None, alias="menuType")
    # 菜单图标
    icon: str | None = None
