"""
分页工具类

本模块提供通用的分页相关工具函数，用于处理分页请求和生成分页响应数据。
支持标准的页码和每页数量参数，并自动处理异常输入值。
"""


def start_page(page_num: int | None, page_size: int | None) -> tuple[int, int]:
    """
    计算分页起始索引和结束索引

    将页码和每页数量转换为分页查询所需的起始索引。
    当传入值无效时（None、0或负数），会自动使用默认值：页码=1，每页数量=10。

    :param page_num: 页码，从1开始计数
    :param page_size: 每页显示的数据条数
    :return: 元组 (page_num, page_size)，确保返回有效值
    """
    page_num = page_num if page_num and page_num > 0 else 1
    page_size = page_size if page_size and page_size > 0 else 10
    return page_num, page_size


def get_data_table(rows: list, total: int) -> dict:
    """
    获取分页数据表格

    生成分页响应的标准数据格式，包含总数、数据行列表以及状态信息。
    返回的字典结构符合通用API响应规范，可直接用于接口返回。

    :param rows: 当前页的分页数据列表
    :param total: 数据库中的总记录条数
    :return: 包含分页信息的字典，格式：{'total': int, 'rows': list, 'code': int, 'msg': str}
    """
    return{
        'total': total,
        'rows': rows,
        'code': 200,
        'msg': '查询列表成功',
    }
