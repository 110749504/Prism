"""子代理抽象基类。

子代理 = 有独立 LLM 实例的子任务执行者。
- 不共享主 agent 的 context window
- 可拥有更便宜/更快的模型实例
- 通过"薄壳工具"被主 agent 间接调用

子类自己负责创建 LLM 实例（从 settings 获取配置）。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from prism.adapters.base import BaseModelAdapter


class BaseAgent(ABC):
    """子代理抽象基类。

    子类重写 run()，封装一次"小专家"任务。
    子类负责在 __init__ 中创建自己的 LLM 实例。
    """

    def __init__(self) -> None:
        """初始化子代理。子类应在自己的 __init__ 中创建 LLM 并调用 super().__init__()。"""
        # 子类应在自己的 __init__ 中设置 self._llm
        self._llm: BaseModelAdapter | None = None

    def _create_llm(self) -> BaseModelAdapter:
        """从 settings 创建 LLM 实例的辅助方法。子类可调用此方法。"""
        from prism.adapters.factory import AdapterFactory
        from prism.config.settings import PrismSettings

        settings = PrismSettings()
        return AdapterFactory.create(settings)

    @abstractmethod
    def run(self, **kwargs: Any) -> Any:
        """执行一次子代理任务，返回结构化结果。"""
        ...


__all__ = ["BaseAgent"]
