"""主循环：编排层核心。

职责：
- 接收用户请求，驱动 agent 完成任务
- 循环：组装 prompt → 调 LLM → 解析响应 → 执行工具 → 更新状态
- 控制循环终止（max_steps、无工具调用、plan 完成）
- 管理短期记忆（追加消息、压缩）
- 管理 plan 状态（step_done、step_failed）

不属于：
- Prompt 拼装（属于 assembler）
- LLM 调用（属于 adapter）
- 工具执行（属于 executor）
- 记忆存储（属于 memory 模块）
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from prism.adapters.base import ModelResponse, ToolCall
from prism.agents.planner import PlannerAgent
from prism.schemas.messages import ChatMessage, TextBlock, ToolResultBlock, ToolUseBlock
from prism.schemas.plan import PlanBlock, parse_step_done_count

if TYPE_CHECKING:
    from prism.adapters.base import BaseModelAdapter
    from prism.config.settings import PrismSettings
    from prism.memory.long_memory import LongTermMemory
    from prism.memory.short_memory import SessionMemory
    from prism.tools.executor import ToolExecutor

    from .assembler import Assembler


class RuntimeLoop:
    """主循环：驱动 agent 完成任务。

    用法：
        loop = RuntimeLoop(settings, llm, assembler, executor, session_memory, planner_agent)
        result = loop.run("帮我重构这个函数")
    """

    def __init__(
        self,
        settings: PrismSettings,
        llm: BaseModelAdapter,
        assembler: Assembler,
        executor: ToolExecutor,
        session_memory: SessionMemory,
        planner_agent: PlannerAgent,
        long_term_memory: LongTermMemory | None = None,
    ) -> None:
        self._settings = settings
        self._llm = llm
        self._assembler = assembler
        self._executor = executor
        self._session_memory = session_memory
        self._planner_agent = planner_agent
        self._long_term_memory = long_term_memory

        # 当前任务状态
        self._current_plan: PlanBlock | None = None
        self._step_count: int = 0

    def run(self, user_request: str) -> str:
        """执行一次用户请求，返回最终响应文本。

        Args:
            user_request: 用户请求文本

        Returns:
            str: agent 的最终响应
        """
        # 1. 初始化：追加用户消息到短期记忆
        user_msg = ChatMessage.from_user(user_request)
        self._session_memory.append(user_msg)

        # 2. 主循环
        final_response = ""
        for step_idx in range(self._settings.max_steps):
            self._step_count = step_idx + 1

            # 0. 压缩短期记忆（超阈值时）
            self._maybe_compress_memory()

            # 2.1 组装 prompt
            prompt = self._assembler.assemble(
                current_request=user_request,
                current_plan=self._current_plan,
            )

            # 2.2 调 LLM
            response = self._llm.complete(
                prompt=prompt,
                max_tokens=self._settings.max_new_tokens,
            )

            # 2.3 追加 assistant 消息到短期记忆
            assistant_msg = self._build_assistant_message(response)
            self._session_memory.append(assistant_msg)

            # 2.4.1 每轮保留最后的文本，防止 max_steps 耗尽时全部丢失
            if response.text:
                final_response = response.text

            # 2.4 解析 plan 状态（如果有）
            self._update_plan_state(response.text)

            # 2.5 处理工具调用
            if response.tool_calls:
                tool_results = self._execute_tools(response.tool_calls)
                # 追加工具结果到短期记忆
                for result in tool_results:
                    self._session_memory.append_tool_result(result)
                # 检查是否有新计划生成（plan 工具被调用）
                self._check_for_new_plan()
                # 继续循环（让 LLM 看到工具结果）
                continue
            elif self._should_continue(response):
                # plan 未完成，继续循环让 LLM 有机会解释
                final_response = response.text or final_response
                continue
            else:
                # 无工具调用且 plan 完成（或无 plan）→ 终止
                final_response = response.text
                break

        # 3. 返回最终响应
        return final_response or "已达到最大步骤数，任务终止。"

    def set_plan(self, plan: PlanBlock) -> None:
        """设置当前任务计划（由外部调用，如 plan 工具）。"""
        self._current_plan = plan

    def get_plan(self) -> PlanBlock | None:
        """获取当前任务计划。"""
        return self._current_plan

    @property
    def session_memory(self) -> SessionMemory:
        """暴露短期记忆（供 CLI 提取长期记忆）。"""
        return self._session_memory

    @property
    def long_term_memory(self) -> LongTermMemory | None:
        """暴露长期记忆（供 CLI 写入）。"""
        return self._long_term_memory

    @property
    def llm(self) -> BaseModelAdapter:
        """暴露 LLM 适配器（供 CLI 提取长期记忆）。"""
        return self._llm

    def reset_session(self) -> None:
        """新对话前清理短期记忆。"""
        self._session_memory.clear()
        self._current_plan = None
        self._step_count = 0

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _build_assistant_message(self, response: ModelResponse) -> ChatMessage:
        """构建 assistant 消息（包含文本和工具调用块）。"""
        content_blocks = []

        # 文本块
        if response.text:
            content_blocks.append(TextBlock(text=response.text))

        # 工具调用块
        for tc in response.tool_calls:
            content_blocks.append(
                ToolUseBlock(
                    id=tc.call_id,
                    name=tc.name,
                    input=tc.args,
                )
            )

        return ChatMessage(role="assistant", content=content_blocks)

    def _execute_tools(self, tool_calls: list[ToolCall]) -> list[ToolResultBlock]:
        """执行工具调用，返回结果块列表。"""
        results = []
        for call in tool_calls:
            result = self._executor.execute(call)
            results.append(result)
        return results

    def _maybe_compress_memory(self) -> None:
        """短期记忆超阈值时触发压缩。

        由 settings.max_messages 控制触发点，
        SessionMemory.maybe_compress() 内部按 max_recent 保留最近消息。
        """
        if not self._settings.context_reduction_enabled:
            return
        if len(self._session_memory) > self._settings.max_messages:
            self._session_memory.maybe_compress()

    def _check_for_new_plan(self) -> None:
        """检查是否有新计划生成（plan 工具被调用后）。"""
        new_plan = self._planner_agent.consume_last_plan()
        if new_plan is not None:
            self._current_plan = new_plan

    def _update_plan_state(self, response_text: str) -> None:
        """根据 LLM 响应更新 plan 状态。

        调用 PlannerAgent 的状态管理方法。
        """
        if self._current_plan is None:
            return

        # 解析 <step_done/> 数量并推进状态
        done_count = parse_step_done_count(response_text)
        if done_count > 0:
            self._planner_agent.step_done(self._current_plan, count=done_count)

        # 检查是否有失败标记（<step_failed/>）
        if re.search(r"<step_failed\s*/>", response_text):
            self._planner_agent.step_failed(self._current_plan, error="LLM 标记步骤失败")

    def _should_continue(self, response: ModelResponse) -> bool:
        """判断是否继续循环。

        调用 PlannerAgent.is_done 判断计划状态。
        """
        # 有工具调用 → 继续
        if response.tool_calls:
            return True

        # plan 未完成 → 继续
        if self._current_plan is not None and not self._planner_agent.is_done(self._current_plan):
            return True

        # 无工具调用且 plan 完成（或无 plan）→ 终止
        return False


__all__ = ["RuntimeLoop"]
