"""Prompt 数据契约。

PromptSections —— 发给 LLM 的完整 prompt 的结构化表示。
每个段持富类型对象，render() 统一做 XML 序列化。
"""

from __future__ import annotations

from pydantic import Field

from prism.schemas.base import PrismBaseModel

from .memory.long_memory import Fact
from .messages import ChatMessage
from .plan import PlanBlock
from .tools import ToolDefinition
from .workspace import WorkspaceSnapshot


class PromptSections(PrismBaseModel):
    """分层 Prompt，render() 输出 XML 包裹的 system/user 两部分。

    system 侧（可 cache）:
      - system: 角色定义
      - tools: 工具 schema
      - project_rules: scope="project" 的 fact

    user 侧（每轮刷新）:
      - workspace: 文件树 + git status
      - current_plan: 任务步骤列表
      - long_term: scope="global" 的 fact
      - short_term: 对话历史
      - current_request: 本轮问题
    """

    system: str = ""
    tools: list[ToolDefinition] = Field(default_factory=list)

    project_rules: list[Fact] = Field(default_factory=list)   # scope="project"
    workspace: WorkspaceSnapshot | None = None

    current_plan: PlanBlock | None = None
    long_term: list[Fact] = Field(default_factory=list)       # scope="global"
    short_term: list[ChatMessage] = Field(default_factory=list)
    current_request: str = ""

    def render(self) -> tuple[list[str], str]:
        """返回 (system_parts, user_text)。

        system_parts 给 adapter 挂到 system/tools 位置；
        user_text 作为单条 user 消息的完整内容。
        """
        system: list[str] = []
        user: list[str] = []

        # ---- system ----
        if self.system:
            system.append(f"<system>\n{self.system}\n</system>")

        if self.project_rules:
            lines = "\n".join(f.to_prompt_line() for f in self.project_rules)
            system.append(f"<project_rules>\n{lines}\n</project_rules>")

        # ---- user ----
        if self.workspace:
            user.append(f"<workspace>\n{self.workspace.format_for_prompt()}\n</workspace>")

        if self.current_plan:
            user.append(f"<current_plan>\n{self.current_plan.render_for_prompt()}\n</current_plan>")

        if self.long_term:
            lines = "\n".join(f.to_prompt_line() for f in self.long_term)
            user.append(f"<long_term>\n{lines}\n</long_term>")

        if self.short_term:
            lines = "\n".join(msg.to_prompt_line() for msg in self.short_term)
            user.append(f"<short_term>\n{lines}\n</short_term>")

        if self.current_request:
            user.append(f"<current_request>\n{self.current_request}\n</current_request>")

        return system, "\n\n".join(user)


__all__ = ["PromptSections"]
