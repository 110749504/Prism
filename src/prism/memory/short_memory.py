"""短期记忆：当前会话的对话历史 + 压缩策略。

继承 schemas.memory.ShortMemory（数据契约），本模块只加行为。
"""

from __future__ import annotations

from prism.adapters.base import BaseModelAdapter
from prism.schemas.compression import CompressionStrategy  # noqa: F401 兼容旧导入
from prism.schemas.memory.short_memory import ShortMemory
from prism.schemas.messages import ChatMessage, ToolResultBlock
from prism.schemas.prompts import PromptSections


# ============================================================================
# HistorySummaryStrategy 已迁移至 prism.compression.llm_summary
# 从 prism.compression 导入即可
# ============================================================================

class SessionMemory(ShortMemory):
    """当前会话的对话历史（短期记忆 / in-context）。

    继承 schemas.memory.ShortMemory，只加行为：
    - append / append_tool_result  写入
    - maybe_compress               超阈值压缩
    - get_for_request              供提取器读取（返回渲染后字符串）
    - get_messages                 供 Assembler 读取（返回结构化列表）
    """

    def set_strategy(self, strategy: CompressionStrategy) -> None:
        self._strategy = strategy

    # ---- 写入 -------------------------------------------------------

    def append(self, msg: ChatMessage) -> None:
        self._messages.append(msg)

    def append_tool_result(self, block: ToolResultBlock) -> None:
        self._messages.append(ChatMessage(role="user", content=[block]))

    def get_messages(self) -> list[ChatMessage]:
        return list(self._messages)

    # ---- 压缩 -------------------------------------------------------

    def maybe_compress(self) -> None:
        """超阈值时压缩早段 → 新 summary，保留最近 n 条。"""
        if self._strategy is None:
            raise RuntimeError("SessionMemory.strategy 未注入；请先调 set_strategy(...)")
        if len(self._messages) <= self._max_recent:
            return

        split = len(self._messages) - self._max_recent
        early = self._messages[:split]
        recent = self._messages[split:]

        early_text = "\n".join(msg.to_prompt_line() for msg in early)
        combined = (
            f"{self._early_summary}\n\n{early_text}".strip()
            if self._early_summary
            else early_text
        )
        self._early_summary = self._strategy.compress(combined, max_chars=self._max_summary_chars)
        self._messages = recent

    # ---- 读取 -------------------------------------------------------

    def get_for_request(self) -> str:
        """返回历史渲染字符串。提取器用此方法拿到文本后拼入 LLM prompt。"""
        parts: list[str] = []
        if self._early_summary:
            parts.append("## 早期摘要")
            parts.append(self._early_summary)
            parts.append("")
        if self._messages:
            parts.append(f"## 最近 {len(self._messages)} 条对话")
            for msg in self._messages:
                parts.append(msg.to_prompt_line())
        return "\n".join(parts)

    # ---- 查询 -------------------------------------------------------

    def __len__(self) -> int:
        return len(self._messages)

    def clear(self) -> None:
        self._messages.clear()
        self._early_summary = ""


__all__ = ["SessionMemory"]
