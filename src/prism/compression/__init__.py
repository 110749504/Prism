"""压缩模块：文本压缩策略集合。

提供：
- CompressionStrategy: 抽象基类
- TruncationStrategy: 软截断（在自然语言边界切割）
- HistorySummaryStrategy: LLM 语义摘要
"""

from prism.schemas.compression import CompressionStrategy
from prism.compression.llm_summary import HistorySummaryStrategy
from prism.compression.truncation import TruncationStrategy

__all__ = [
    "CompressionStrategy",
    "HistorySummaryStrategy",
    "TruncationStrategy",
]