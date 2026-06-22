"""智谱 embedding-3 适配器。

使用方式：
    from prism.adapters.zhipu_embedding import ZhipuEmbeddingAdapter
    
    adapter = ZhipuEmbeddingAdapter()                    # 从 env ZHIPU_API_KEY 读
    adapter = ZhipuEmbeddingAdapter(api_key="xxx")      # 显式传入（测试用）
    
    resp = adapter.embed(["hello", "world"])
    print(len(resp.vectors[0]))   # 1024

API key 获取：
- https://bigmodel.cn/usercenter/apikeys
- 免费档：embedding-3 有一定免费额度
- 变量名：ZHIPU_API_KEY（与 LLM 适配器约定一致）

依赖：
    pip install zai-sdk
"""

import os

from prism.schemas.embedding_base import BaseEmbeddingAdapter, EmbeddingResponse


# embedding-3 输出维度（Zhipu 官方固定）
EMBEDDING_3_DIM = 2048  # 智谱 embedding-3 默认返回 2048 dim（可指定 1024/1536/2048 等）

# 单批最大文本数（避免超 token 限制；embedding-3 单批 8K token，64 条短文本一般够）
MAX_BATCH_SIZE = 64


class ZhipuEmbeddingAdapter(BaseEmbeddingAdapter):
    """智谱 embedding-3 适配器。"""

    def __init__(self, api_key: str | None = None, model: str = "embedding-3"):
        super().__init__(model=model, dim=EMBEDDING_3_DIM)
        self._api_key = api_key or os.environ.get("ZHIPU_API_KEY")
        if not self._api_key:
            raise ValueError(
                "ZhipuEmbeddingAdapter 需要 api_key："
                "显式传参 或 设置环境变量 ZHIPU_API_KEY"
            )
        # 懒加载 SDK（避免 import 时强制依赖 zai）
        from zai import ZhipuAiClient
        self._client = ZhipuAiClient(api_key=self._api_key)

    def embed(self, texts: list[str]) -> EmbeddingResponse:
        """对一组文本生成 embedding 向量。

        超长批次自动分块（MAX_BATCH_SIZE 条/批）。
        """
        if not texts:
            return EmbeddingResponse(vectors=[], model=self.model, dim=self.dim)

        all_vectors: list[list[float]] = []
        for start in range(0, len(texts), MAX_BATCH_SIZE):
            batch = texts[start : start + MAX_BATCH_SIZE]
            response = self._client.embeddings.create(
                model=self.model,
                input=batch,
            )
            # Zhipu SDK 返回：response.data 是 list，元素有 .embedding 字段
            for item in response.data:
                all_vectors.append(item.embedding)

        return EmbeddingResponse(vectors=all_vectors, model=self.model, dim=self.dim)


__all__ = ["ZhipuEmbeddingAdapter", "EMBEDDING_3_DIM"]
