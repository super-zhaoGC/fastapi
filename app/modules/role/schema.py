from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class RoleRead(BaseModel):
    """
    角色读取模型

    model_config 说明（Pydantic v2）:
    - from_attributes=True: 允许 model_validate() 直接接收 ORM 实体（Role 对象）。
      少了这个配置，Pydantic 只接受 dict，会报
      "Input should be a valid dictionary or instance of RoleRead"
    - populate_by_name=True: 字段都声明了 alias（roleId 等），允许按字段名赋值/取值
    """
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    role_id:int = Field(alias="roleId",description="角色ID")
    role_name:str = Field(alias="roleName",description="角色名称")
    role_sort:int = Field(alias="roleSort",description="显示排序")
    menu_ids:list[int] = Field(alias="menuIds",description="菜单ID列表")
    create_time:datetime = Field(alias="createTime",description="创建时间")
    update_time:datetime = Field(alias="updateTime",description="更新时间")
    @field_serializer("create_time")
    def serialize_time(self, value: datetime | None):
        """时间格式化: 返回给前端时统一显示为 xxxx-xx-xx xx:xx:xx"""
        if value is None:
            return None
        return value.strftime("%Y-%m-%d %H:%M:%S")
    @field_serializer("update_time")
    def serialize_time(self, value: datetime | None):
        """时间格式化: 返回给前端时统一显示为 xxxx-xx-xx xx:xx:xx"""
        if value is None:
            return None
        return value.strftime("%Y-%m-%d %H:%M:%S")

class RoleAddOrUpdate(BaseModel):
    """
    角色新增或更新模型
    """
    role_id:int|None=Field(default=None,alias="roleId",description="角色ID")
    role_name:str |None= Field(alias="roleName",description="角色名称")
    role_sort:int |None= Field(alias="roleSort",description="显示排序")
    menu_ids:list[int] |None= Field(alias="menuIds",description="菜单ID列表")
