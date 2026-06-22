"""软截断策略：在自然语言边界切割。

在指定字符数限制内，从高到低搜索边界：
  段落(\\n\\n) → 句子(。！？) → 分句(；;) → 分句(,，) → 空格(单词) → 硬截断

比硬截断对 LLM 更友好，因为截断点落在语义边界上。
"""

from __future__ import annotations

from prism.schemas.compression import CompressionStrategy


class TruncationStrategy(CompressionStrategy):
    """软截断策略：在自然语言边界切割。

    用法：
        ts = TruncationStrategy()
        truncated = ts.compress(long_text, max_chars=4000)
    """

    # 边界优先级（从高到低）
    BOUNDARIES: list[tuple[str, int]] = [
        # (正则, 保留字符数偏移)
        (r"\n\n", 0),          # 段落边界
        (r"[。！？]", 1),      # 句子结束（保留标点）
        (r"[；;]", 1),         # 分句
        (r"[，,]", 1),         # 逗号
        (r"\s", 0),            # 空格（单词边界）
    ]

    def compress(self, content: str, *, max_chars: int) -> str:
        """在自然语言边界处截断文本。

        Args:
            content: 原始文本
            max_chars: 目标最大字符数

        Returns:
            截断后的文本（≤ max_chars）
        """
        if len(content) <= max_chars:
            return content

        # 取 max_chars 附近的一小段，搜索最近的边界
        search_window = content[: min(max_chars + 500, len(content))]

        for pattern, keep_offset in self.BOUNDARIES:
            # 在 max_chars 之前找最后一个匹配
            prefix = search_window[:max_chars]
            match = None
            for m in __import__("re").finditer(pattern, prefix):
                match = m
            if match is not None:
                cut = match.end() + keep_offset
                if cut <= max_chars:
                    return content[:cut]

        # 全部边界都没找到 → 硬截断
        return content[:max_chars]


__all__ = ["TruncationStrategy"]