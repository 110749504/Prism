"""子代理模块：独立 LLM 调用的小专家。

BaseAgent 是抽象基类，子代理自己声明依赖。
- PlannerAgent: 任务规划（调 LLM 一次生成 PlanBlock）
- ReviewerAgent: 代码审计（独立 cheap LLM，支持 staged/unstaged/last_commit 范围）

同时包含计划状态管理（纯函数）：
- step_done / step_failed / is_done / current_step
- parse_plan / parse_step_done_count
- PLAN_PROMPT / STEP_DONE_RULE

调用关系：
- 不被 runtime 直接编排
- 通过"薄壳工具"被主 agent 间接调用
  （主 agent 视角："调 plan 工具" → 实际触发 PlannerAgent）
  （主 agent 视角："调 audit 工具" → 实际触发 ReviewerAgent）
"""

from .base import BaseAgent
from .planner import (
    PLAN_PROMPT,
    STEP_DONE_RULE,
    PlannerAgent,
    parse_plan,
)
from prism.schemas.plan import parse_step_done_count
from .reviewer import AUDIT_SYSTEM_PROMPT, FOCUS_PREFIX_TEMPLATE, ReviewerAgent

__all__ = [
    "BaseAgent",
    "ReviewerAgent",
    "PlannerAgent",
    "PLAN_PROMPT",
    "STEP_DONE_RULE",
    "AUDIT_SYSTEM_PROMPT",
    "FOCUS_PREFIX_TEMPLATE",
    "parse_plan",
    "parse_step_done_count",
]
