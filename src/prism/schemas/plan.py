"""任务规划数据契约。

字段声明 + prompt 渲染 + 解析函数。
状态管理归 prism.agents.planner。
"""

from __future__ import annotations

import re
from typing import Literal

from prism.schemas.base import PrismBaseModel


class PlanStep(PrismBaseModel):
    """单个执行步骤。"""

    description: str
    status: Literal["pending", "in_progress", "done", "skipped", "failed"] = "pending"
    facts: dict[str, str] = {}


class PlanBlock(PrismBaseModel):
    """当前任务的完整规划。"""

    goal: str
    steps: list[PlanStep] = []
    current_index: int = 0

    def render_for_prompt(self) -> str:
        """渲染为 prompt 中的步骤列表行。"""
        lines = []
        for i, step in enumerate(self.steps):
            marker = {
                "done":        "[done]     ",
                "in_progress": "[now]      ",
                "pending":     "[pending]  ",
                "skipped":     "[skipped]  ",
                "failed":      "[failed]   ",
            }.get(step.status, "[pending]  ")

            if i == self.current_index and step.status == "pending":
                marker = "[now]      "

            line = f"{marker} step {i}: {step.description}"
            if step.facts:
                facts_str = ", ".join(f"{k}={v}" for k, v in step.facts.items())
                line += f"  -> {facts_str}"
            lines.append(line)
        return "\n".join(lines)


# ============================================================================
# 解析函数
# ============================================================================


def parse_plan(text: str, goal: str) -> PlanBlock:
    """从 LLM 回复中提取 <plan><step>...</step></plan> 块。"""
    m = re.search(r"<plan>(.*?)</plan>", text, re.DOTALL)
    body = m.group(1) if m else text
    raw = re.findall(r"<step>(.*?)</step>", body, re.DOTALL)
    steps = [PlanStep(description=s.strip()) for s in raw if s.strip()]
    return PlanBlock(goal=goal, steps=steps)


def parse_step_done_count(text: str) -> int:
    """扫描回复中的 <step_done/> 标签数量。

    runtime 每轮调此函数，按返回的 count 调 step_done(count=n)。
    """
    return len(re.findall(r"<step_done\s*/>", text))


__all__ = ["PlanBlock", "PlanStep", "parse_plan", "parse_step_done_count"]
