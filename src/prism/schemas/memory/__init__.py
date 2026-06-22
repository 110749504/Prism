"""memory 数据契约包（schemas.memory）。

类结构：
- short_memory.py   ShortMemory 短期记忆数据
- long_memory.py    LongMemory 长期记忆数据 + Fact / FactTag / resolve_scope

行为（commit / retrieve / promote_from / append / compress）归 prism.memory。
"""

from .long_memory import Fact, FactTag, LongMemory, resolve_scope
from .short_memory import ShortMemory

__all__ = [
    "ShortMemory",
    "LongMemory",
    "Fact",
    "FactTag",
    "resolve_scope",
]
