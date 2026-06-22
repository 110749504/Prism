"""plan 工具定义：薄壳工具，内部调 PlannerAgent 子代理。

调用关系：
主 agent 调 plan 工具 → 工具内部调 PlannerAgent.run() → 返回渲染后的步骤列表

与 audit 工具同理：工具只做"参数解析 + 调用子代理 + 输出格式化"。
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...agents.planner import PlannerAgent
from ...schemas.tools import ToolDefinition


class PlanParams(BaseModel):
    """plan 入参。"""

    task: str = Field(..., description="需要拆解为步骤的任务描述")


class PlanTool(ToolDefinition):
    """将复杂任务拆解为可执行的步骤列表（通过子代理）。"""

    name: str = "plan"
    description: str = (
        "将复杂任务拆解为可执行的步骤列表。\n"
        "内部启动子代理独立分析并生成步骤。\n"
        "每个步骤是一个原子操作（一次文件修改或工具调用）。\n"
        "非高危：只读，不修改文件。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: PlanParams.model_json_schema())
    risky: bool = False
    examples: list[str] = [
        'plan(task="重构 schemas 层的数据契约")',
        'plan(task="给项目添加热加载功能")',
    ]
    params_model: ClassVar[type[BaseModel]] = PlanParams

    def __init__(self, planner_agent: PlannerAgent) -> None:
        super().__init__()
        self._planner = planner_agent

    def __call__(self, params: PlanParams) -> str:
        plan = self._planner.run(task=params.task)
        return plan.render_for_prompt()
