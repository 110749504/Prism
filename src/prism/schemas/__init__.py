"""Prism 数据契约层。

全项目的数据结构定义，使用 Pydantic 进行显式约束。
"""

from .base import PrismBaseModel
from .compression import CompressionStrategy
from .memory.long_memory import Fact, FactTag, LongMemory, resolve_scope
from .memory.short_memory import ShortMemory
from .messages import (
    ChatMessage,
    ContentBlock,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
)
from .plan import PlanBlock, PlanStep
from .prompts import PromptSections
from .review import ReviewResult
from .tools import ToolDefinition, ValidationResult
from .workspace import WorkspaceSnapshot

__all__ = [
    "PrismBaseModel",
    "ChatMessage", "ContentBlock", "TextBlock", "ToolResultBlock", "ToolUseBlock",
    "PromptSections",
    "ToolDefinition", "ValidationResult",
    "WorkspaceSnapshot",
    "CompressionStrategy",
    "ReviewResult",
    # memory
    "ShortMemory", "LongMemory", "Fact", "FactTag", "resolve_scope",
    # plan
    "PlanBlock", "PlanStep",
]
