"""工具相关数据契约。

本模块只定义两个跨厂商无关的 Pydantic 模型：
- `ToolDefinition`：工具的元数据 + JSON Schema 形态参数
- `ValidationResult`：参数校验结果

具体的工具实现与注册中心放在 `src/prism/tools/` 模块：
- `src/prism/tools/definitions/`：各工具的 Pydantic 入参 + 可调用类
- `src/prism/tools/registry.py`：ToolRegistry

"""

from typing import Any

from pydantic import Field

from .base import PrismBaseModel


class ToolDefinition(PrismBaseModel):
    """工具完整定义。

    - 工具元数据（name / description）
    - 参数结构（标准 JSON Schema 字典）
    - 业务控制扩展字段（risky / examples）
    """

    name: str = Field(..., description="工具的唯一标识符，如 'read_file'")
    description: str = Field(..., description="工具的功能描述，供大模型理解使用")
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="符合 JSON Schema 规范的参数定义字典",
    )
    risky: bool = Field(
        default=False, description="是否为高危工具，需要人类确认(Human-in-the-loop)"
    )
    examples: list[str] = Field(default_factory=list, description="Few-shot 示例，用于 Prompt 增强")



#这里与messages.py中的ToolResultBlock的代码逻辑是一致的，但是为了业务逻辑更清晰，不复用而是重新定义
#相关的转化逻辑在executor中
class ValidationResult(PrismBaseModel):
    """参数校验结果。"""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    sanitized_args: dict[str, Any] = Field(default_factory=dict)
