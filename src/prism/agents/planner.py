"""任务规划：子代理 + 状态管理 + prompt 模板。

职责：
- PlannerAgent: 子代理，调 LLM 一次生成 PlanBlock；同时提供计划状态管理方法
- prompt 模板: PLAN_PROMPT / STEP_DONE_RULE

PlannerAgent 被 PlanTool（薄壳工具）持有，主 LLM 通过 tool_use("plan") 间接调用。
状态管理方法（is_done / current_step / step_done / step_failed）供 runtime 每轮
扫描 <step_done/> 后调用。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from prism.agents.base import BaseAgent
from prism.schemas.plan import PlanBlock, PlanStep, parse_plan

if TYPE_CHECKING:
    from prism.schemas.memory.long_memory import Fact
    from prism.schemas.workspace import WorkspaceSnapshot


# ============================================================================
# prompt 模板
# ============================================================================

PLAN_PROMPT = (
    "你是任务规划助手。根据任务描述拆解为可执行的步骤列表。\n"
    "每个步骤必须是一个原子操作（一次明确的文件修改或一次工具调用）。\n"
    "输出格式：\n"
    "<plan>\n"
    "<step>分析当前项目结构</step>\n"
    "<step>修改 schemas 层的数据契约</step>\n"
    "<step>更新 memory 模块的 import</step>\n"
    "<step>运行验证脚本</step>\n"
    "</plan>\n"
    "只输出 <plan> 块，不要加解释。"
)

# runtime 拼入主 system prompt，主 LLM 始终知道此规则。
STEP_DONE_RULE = (
    "当你完成一个或多个计划步骤时，在回复末尾用标签标记。\n"
    "每完成一步加一个 <step_done/>。如果一步完成多个步骤，每步各加一个。\n"
    "例：完成了步骤 0 → <step_done/>\n"
    "例：完成了步骤 0 和 1 → <step_done/><step_done/>"
)


# ============================================================================
# PlannerAgent（子代理 + 状态管理）
# ============================================================================

class PlannerAgent(BaseAgent):
    """任务规划子代理：调 LLM 一次，拆解任务为 PlanBlock。

    被 PlanTool（薄壳工具）持有，主 LLM 通过 tool_use("plan") 间接调用。
    内部从 settings 创建自己的 LLM 实例。

    同时提供计划状态管理方法，供 runtime 每轮调用：
    - is_done(plan) → bool
    - current_step(plan) → PlanStep | None
    - step_done(plan, count=1) → None
    - step_failed(plan, error="") → str

    用法：
        agent = PlannerAgent()
        plan = agent.run("重构 schemas 层", workspace=ws, project_rules=..., long_term=...)

        # 之后 runtime 用：
        agent.step_done(plan, count=2)
        if agent.is_done(plan):
            ...
    """

    def __init__(self) -> None:
        super().__init__()
        self._llm = self._create_llm()
        self._last_plan: PlanBlock | None = None

    @property
    def last_plan(self) -> PlanBlock | None:
        """最近一次生成的计划（供 runtime 拾取）。"""
        return self._last_plan

    def consume_last_plan(self) -> PlanBlock | None:
        """取出并清空 last_plan（防止重复消费）。"""
        plan = self._last_plan
        self._last_plan = None
        return plan

    # ------------------------------------------------------------------
    # 子代理核心：生成计划
    # ------------------------------------------------------------------

    def run(
        self,
        task: str,
        *,
        workspace: "WorkspaceSnapshot | None" = None,
        project_rules: "list[Fact] | None" = None,
        long_term: "list[Fact] | None" = None,
    ) -> PlanBlock:
        from prism.schemas.prompts import PromptSections

        prompt = PromptSections(
            system=PLAN_PROMPT,
            workspace=workspace,
            project_rules=project_rules or [],
            long_term=long_term or [],
            current_request=f"任务：{task}",
        )
        resp = self._llm.complete(prompt=prompt, max_tokens=2000)
        plan = parse_plan(resp.text, task)
        self._last_plan = plan
        return plan

    # ------------------------------------------------------------------
    # 状态管理方法（供 runtime 调用）
    # ------------------------------------------------------------------

    def is_done(self, plan: PlanBlock) -> bool:
        """判断计划是否已完成（所有步骤终态）。"""
        return all(s.status in ("done", "skipped", "failed") for s in plan.steps)

    def current_step(self, plan: PlanBlock) -> PlanStep | None:
        """返回当前步骤，如果索引越界则返回 None。"""
        if 0 <= plan.current_index < len(plan.steps):
            return plan.steps[plan.current_index]
        return None

    def step_done(self, plan: PlanBlock, count: int = 1) -> None:
        """标记当前步骤为 done，推进 current_index。

        每次推进前检查 current_step 是否为 None，
        防止 current_index 超出 steps 范围。
        """
        for _ in range(count):
            step = self.current_step(plan)
            if step is None:
                break
            step.status = "done"
            plan.current_index += 1

    def step_failed(self, plan: PlanBlock, error: str = "") -> str:
        """标记当前步骤失败，返回错误描述供 runtime 拼入下轮 prompt。"""
        step = self.current_step(plan)
        if step is None:
            return ""

        step.status = "failed"
        step.facts["_error"] = error
        return f"步骤 '{step.description}' 失败: {error}"