"""Runtime 初始化：组装所有组件。

提供 create_runtime() 函数，一次性创建 runtime 所需的所有组件。
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from prism.adapters.factory import AdapterFactory
from prism.agents.planner import PlannerAgent
from prism.config.settings import PrismSettings
from prism.memory.long_memory import LongTermMemory
from prism.compression import HistorySummaryStrategy
from prism.memory.short_memory import SessionMemory
from prism.tools.definitions import create_full_registry
from prism.tools.executor import ToolExecutor

from .assembler import Assembler
from .loop import RuntimeLoop

if TYPE_CHECKING:
    from prism.schemas.embedding_base import BaseEmbeddingAdapter


def create_runtime(
    settings: PrismSettings | None = None,
    embedding: "BaseEmbeddingAdapter | None" = None,
) -> RuntimeLoop:
    """创建完整的 runtime 环境。
    
    Args:
        settings: 配置，None 则从环境变量加载
        embedding: Embedding 适配器，None 则禁用长期记忆
    
    Returns:
        RuntimeLoop: 可直接调用的 runtime 实例
    """
    # 1. 加载配置
    if settings is None:
        settings = PrismSettings()
    
    # 2. 创建主 LLM
    llm = AdapterFactory.create(settings)
    
    # 3. 创建 PlannerAgent（复用给 tool registry 和 runtime loop）
    planner_agent = PlannerAgent()
    
    # 4. 创建工具注册表（8 个工具，复用同一个 planner_agent）
    tool_registry = create_full_registry(planner_agent=planner_agent)
    
    # 5. 创建工具执行器
    executor = ToolExecutor(tool_registry)
    
    # 6. 创建短期记忆（注入压缩策略）
    session_memory = SessionMemory(
        max_recent=5,  # 保留最近 5 条消息
        max_summary_chars=settings.context_window // 2,  # 摘要占一半上下文
    )
    if settings.context_reduction_enabled:
        strategy = HistorySummaryStrategy(llm)
        session_memory.set_strategy(strategy)
    
    # 7. 创建长期记忆（如果提供了 embedding）
    long_term_memory = None
    if embedding is not None and settings.memory_enabled:
        long_term_memory = LongTermMemory(
            cwd=settings.workspace_root or ".",
            embedding=embedding,
            global_dir=Path(settings.workspace_root) / ".prism" if settings.workspace_root else None,
            max_chars=settings.context_window // 2,
        )
    
    # 8. 创建 assembler
    assembler = Assembler(
        settings=settings,
        tool_registry=tool_registry,
        session_memory=session_memory,
        long_term_memory=long_term_memory,
    )
    
    # 9. 创建 runtime loop（注入 planner_agent 用于状态管理）
    loop = RuntimeLoop(
        settings=settings,
        llm=llm,
        assembler=assembler,
        executor=executor,
        session_memory=session_memory,
        planner_agent=planner_agent,
        long_term_memory=long_term_memory,
    )
    
    return loop


__all__ = ["create_runtime"]

