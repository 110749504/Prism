"""Runtime 模块：编排层。

包含：
- Assembler: Prompt 组装器，从各模块收集数据拼装 PromptSections
- RuntimeLoop: 主循环，驱动 agent 完成任务
- create_runtime: 一键创建完整 runtime 环境

职责：
- 编排 LLM 调用、工具执行、记忆管理
- 控制循环终止条件
- 管理 plan 状态和短期记忆

不属于：
- 具体的 Prompt 拼装逻辑（属于 assembler）
- LLM 调用（属于 adapter）
- 工具执行（属于 executor）
- 记忆存储（属于 memory 模块）
"""

from .assembler import Assembler
from .init import create_runtime
from .loop import RuntimeLoop

__all__ = [
    "Assembler",
    "RuntimeLoop",
    "create_runtime",
]
