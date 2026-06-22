"""压缩策略：契约定义。

职责：
- CompressionStrategy(ABC): 抽象接口，声明 compress(content, max_chars) → str
- 具体实现（TruncationStrategy, HistorySummaryStrategy）在 prism.compression 模块中
"""

from __future__ import annotations

import abc


class CompressionStrategy(abc.ABC):
    """压缩策略抽象基类。

    将一段文本压缩到指定字符数以内，保留关键信息。
    所有压缩策略（截断、LLM 摘要等）都实现此接口。
    """

    @abc.abstractmethod
    def compress(self, content: str, *, max_chars: int) -> str:
        """压缩文本。

        Args:
            content: 原始文本
            max_chars: 目标最大字符数

        Returns:
            压缩后的文本（≤ max_chars）
        """
        ...


__all__ = ["CompressionStrategy"]