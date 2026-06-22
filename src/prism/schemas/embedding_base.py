"""Embedding 适配器抽象基类。

与 BaseModelAdapter 平级，区别：
- BaseModelAdapter：生成式（LLM，输入 prompt → 输出文本）
- BaseEmbeddingAdapter：表示式（输入文本 → 输出向量）

调用方（LongTermMemory）只关心：给我文本，我拿回向量。
"""

from abc import ABC, abstractmethod

from prism.schemas.base import PrismBaseModel


class EmbeddingResponse(PrismBaseModel):
    """统一 embedding 响应。

    无论底层是 Zhipu、OpenAI、Cohere，
    都统一为这个结构返回给上层。
    """

    vectors: list[list[float]]   # 与输入顺序一一对应
    model: str = ""              # 实际使用的模型名
    dim: int = 0                 # 向量维度（用于校验）


class BaseEmbeddingAdapter(ABC):
    """Embedding 适配器抽象基类。

    约束：
    - 输入 list[str]，输出 list[list[float]]，顺序一致
    - 批量化（不要每条文本调一次 API）
    - 不做缓存（缓存由 LongTermMemory 持久化在 jsonl 里管）
    """

    def __init__(self, model: str = "", dim: int = 0):
        self.model = model
        self.dim = dim

    @abstractmethod
    def embed(self, texts: list[str]) -> EmbeddingResponse:
        """对一组文本生成 embedding 向量。

        Args:
            texts: 待向量化的文本列表（建议单批 ≤ 64 条，避免超 token 限制）

        Returns:
            EmbeddingResponse: 向量列表，与输入顺序一一对应
        """
        ...

    def embed_one(self, text: str) -> list[float]:
        """单条文本的便捷方法（内部仍走 embed）。"""
        return self.embed([text]).vectors[0]


__all__ = ["BaseEmbeddingAdapter", "EmbeddingResponse"]
