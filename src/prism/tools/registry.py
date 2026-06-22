"""工具注册中心。

职责：
- 注册 / 注销 / 查找 `ToolDefinition` 实例
- 暴露 `all() -> list[ToolDefinition]` 给上层（与 `PromptSections.tools` 字段同形）

不属于：
- 参数校验（属于 `prism.tools.validation`，由 `ToolExecutor` 调用）
- 工具调用（属于 `ToolDefinition.__call__`）
- 厂商格式转换（属于 adapter 层）
"""

from ..schemas.tools import ToolDefinition


class ToolRegistry:
    """工具注册中心。

    设计原则：
    - 注册的 `tool` 可以是 `ToolDefinition` 实例或子类（自动实例化）。
    - 名字重复时后者覆盖前者。
    - 构造时可传入初始工具列表，免去多次 `register` 调用。
    """

    def __init__(self, tools: list[ToolDefinition] | None = None) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        for tool in tools or []:
            self.register(tool)

    # ----------------- 注册 / 注销 -----------------

    def register(self, tool: ToolDefinition | type[ToolDefinition]) -> None:
        """注册一个工具。接受实例或类（自动实例化）。"""
        if isinstance(tool, type) and issubclass(tool, ToolDefinition):
            tool = tool()
        if not isinstance(tool, ToolDefinition):
            raise TypeError(
                f"expected ToolDefinition, got {type(tool).__name__}"
            )
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)

    # ----------------- 查找 -----------------

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def contains(self, name: str) -> bool:
        return name in self._tools

    def all(self) -> list[ToolDefinition]:
        """导出为 `list[ToolDefinition]`，与 `PromptSections.tools` 字段同形。"""
        return list(self._tools.values())

    def names(self) -> list[str]:
        return list(self._tools.keys())


__all__ = ["ToolRegistry"]
