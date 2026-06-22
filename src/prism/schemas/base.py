"""Schema 基础定义。"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PrismBaseModel(BaseModel):
    """所有 Prism Schema 的基类。

    统一配置：
    - extra="forbid": 拒绝未定义字段，防止拼写错误导致的数据静默丢失
    - validate_assignment=True: 赋值时自动校验
    - populate_by_name=True: 支持通过字段名赋值
    """

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        populate_by_name=True,
        use_enum_values=True,
    )

    def model_dump_json_safe(self) -> dict[str, Any]:
        """导出为 JSON 安全的字典（处理 datetime 等特殊类型）。"""
        return self.model_dump(mode="json")


