"""audit 工具定义：薄壳工具，内部调 ReviewerAgent 子代理。

调用关系：
主 agent 调 audit 工具 → 工具内部调 ReviewerAgent.run() → 返回渲染后的审计结果

与 plan 工具同理：工具只做"参数解析 + 调用子代理 + 输出格式化"。
"""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field

from ...agents.reviewer import ReviewerAgent
from ...schemas.tools import ToolDefinition


class AuditParams(BaseModel):
    """audit 入参。"""

    scope: Literal["staged", "unstaged", "last_commit"] = Field(
        default="unstaged",
        description="审计范围：staged（已暂存）/ unstaged（未暂存）/ last_commit（最近 commit）",
    )
    focus: str | None = Field(
        default=None,
        description="关注点，如'安全'、'性能'、'可读性'，留空则全面审计",
    )


class AuditTool(ToolDefinition):
    """对当前代码变更做一次深度审计（通过子代理）。"""

    name: str = "audit"
    description: str = (
        "对当前代码变更做一次深度审计。\n"
        "内部启动子代理独立分析并生成审计结果。\n"
        "审计维度：正确性、安全性、性能、可读性、可维护性。\n"
        "非高危：只读，不修改文件。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: AuditParams.model_json_schema())
    risky: bool = False
    examples: list[str] = [
        'audit()',
        'audit(scope="staged")',
        'audit(scope="unstaged", focus="安全")',
        'audit(scope="last_commit", focus="性能")',
    ]
    params_model: ClassVar[type[BaseModel]] = AuditParams

    def __init__(self, reviewer_agent: ReviewerAgent) -> None:
        super().__init__()
        self._reviewer = reviewer_agent

    def __call__(self, params: AuditParams) -> str:
        result = self._reviewer.run(scope=params.scope, focus=params.focus)
        return result.format_for_tool_result()
