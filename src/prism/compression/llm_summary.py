"""LLM 摘要压缩策略：调 LLM 做语义总结。

将对话历史压缩到指定字符数，保留关键决策、约束、用户偏好。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from prism.schemas.compression import CompressionStrategy

if TYPE_CHECKING:
    from prism.adapters.base import BaseModelAdapter


class HistorySummaryStrategy(CompressionStrategy):
    """对话历史压缩：调 LLM 做语义总结。"""

    SYSTEM_PROMPT = (
        "你是一个对话历史压缩助手。"
        "把给定的对话历史压缩到指定字符数以内，"
        "保留关键决策、约束、用户偏好、未决问题，"
        "删除冗余确认和重复说明。"
    )

    def __init__(self, llm: "BaseModelAdapter") -> None:
        self._llm = llm

    def compress(self, content: str, *, max_chars: int) -> str:
        from prism.schemas.prompts import PromptSections

        prompt = PromptSections(
            system=self.SYSTEM_PROMPT,
            current_request=f"请把以下对话历史压缩到 {max_chars} 字符以内：\n\n{content}",
        )
        resp = self._llm.complete(prompt=prompt, max_tokens=max(max_chars // 2, 256))
        return resp.text.strip()[:max_chars]


__all__ = ["HistorySummaryStrategy"]