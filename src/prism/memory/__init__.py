"""记忆模块：短期 / 长期 + 提取引擎。

分层：
- schemas/memory/  数据契约（ShortMemory / LongMemory / Fact / FactTag）
- memory/           业务实现（SessionMemory / LongTermMemory / extractor）

类结构：
- short_memory.py   SessionMemory(ShortMemory) + HistorySummaryStrategy
- long_memory.py    LongTermMemory(LongMemory)：仓库（commit / retrieve / promote_from）
- extractor.py       提取引擎（正则 + LLM），和仓库解耦
"""

from .extractor import extract_facts_from
from .long_memory import LongTermMemory
from prism.compression import HistorySummaryStrategy  # 从 compression 模块导入
from .short_memory import SessionMemory

__all__ = [
    "SessionMemory",
    "LongTermMemory",
    "HistorySummaryStrategy",
    "extract_facts_from",
]
