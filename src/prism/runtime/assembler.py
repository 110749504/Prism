"""Prompt 组装器。

职责：
- 从各模块收集数据（workspace、plan、memory、session）
- 动态注入平台环境信息（OS、Shell）
- 拼装成 PromptSections 供 adapter 调用
- 处理 feature flags（memory_enabled、relevant_memory_enabled 等）

不属于：
- LLM 调用（属于 adapter）
- 工具执行（属于 executor）
- 主循环控制（属于 loop）
"""

from __future__ import annotations

import platform
from typing import TYPE_CHECKING

from prism.agents.planner import STEP_DONE_RULE
from prism.schemas.prompts import PromptSections
from prism.workspace.snapshot import WorkspaceSnapshotter

if TYPE_CHECKING:
    from prism.agents.planner import PlanBlock
    from prism.config.settings import PrismSettings
    from prism.memory.long_memory import LongTermMemory
    from prism.memory.short_memory import SessionMemory
    from prism.tools.registry import ToolRegistry


def _build_platform_prompt() -> str:
    """生成平台环境信息提示，帮助 LLM 选择合适的命令格式。"""
    sysname = platform.system()
    if sysname == "Windows":
        return (
            "## 运行环境\n"
            f"- 操作系统：Windows\n"
            f"- Shell：PowerShell\n"
            f"- 命令约定：用 PowerShell 语法（Get-ChildItem 而非 ls，"
            f"Remove-Item 而非 rm），路径用反斜杠\n"
        )
    elif sysname == "Darwin":
        return (
            "## 运行环境\n"
            f"- 操作系统：macOS\n"
            f"- Shell：bash/zsh\n"
            f"- 命令约定：Unix 风格（ls, rm, cat），路径用正斜杠\n"
        )
    else:
        return (
            "## 运行环境\n"
            f"- 操作系统：Linux\n"
            f"- Shell：bash\n"
            f"- 命令约定：Unix 风格（ls, rm, cat），路径用正斜杠\n"
        )


class Assembler:
    """Prompt 组装器。

    从各模块收集数据，拼装成 PromptSections。
    """

    def __init__(
        self,
        settings: PrismSettings,
        tool_registry: ToolRegistry,
        session_memory: SessionMemory,
        long_term_memory: LongTermMemory | None = None,
    ) -> None:
        self._settings = settings
        self._tool_registry = tool_registry
        self._session_memory = session_memory
        self._long_term_memory = long_term_memory

    def assemble(
        self,
        current_request: str,
        current_plan: "PlanBlock | None" = None,
    ) -> PromptSections:
        """组装一次完整的 PromptSections。

        Args:
            current_request: 当前用户请求
            current_plan: 当前任务计划（可选）

        Returns:
            PromptSections: 拼装好的分层 prompt
        """
        # 1. workspace 快照
        workspace = None
        try:
            workspace = WorkspaceSnapshotter(self._settings.workspace_root).capture()
        except RuntimeError:
            # 非 git 仓库，跳过 workspace
            pass

        # 2. 长期记忆（检索相关事实，区分 project 和 global）
        project_rules = []
        long_term_facts = []
        if self._settings.memory_enabled and self._settings.relevant_memory_enabled:
            if self._long_term_memory is not None:
                # 用 current_request 作为查询，检索相关事实
                query = current_request
                if current_plan:
                    query = f"{current_plan.goal} {current_request}"
                retrieved_facts = self._long_term_memory.retrieve(query, top_k=10)
                
                # 按 scope 分流：project → project_rules，global → long_term
                for fact in retrieved_facts:
                    if fact.scope == "project":
                        project_rules.append(fact)
                    else:  # scope == "global"
                        long_term_facts.append(fact)

        # 3. 短期记忆（对话历史）
        short_term_messages = []
        if self._settings.context_reduction_enabled:
            # 可能已经压缩过，直接取
            short_term_messages = self._session_memory.get_messages()

        # 4. 工具定义
        tools = self._tool_registry.all()

        # 5. 拼装 system prompt（拼入平台信息 + STEP_DONE_RULE）
        system_prompt = self._settings.system_prompt + "\n\n" + _build_platform_prompt()
        if current_plan is not None:
            system_prompt = f"{system_prompt}\n\n{STEP_DONE_RULE}"

        # 6. 拼装 PromptSections
        return PromptSections(
            system=system_prompt,
            tools=tools,
            project_rules=project_rules,  # scope=project 的 facts
            workspace=workspace,
            current_plan=current_plan,
            long_term=long_term_facts,     # scope=global 的 facts
            short_term=short_term_messages,
            current_request=current_request,
        )


__all__ = ["Assembler"]
