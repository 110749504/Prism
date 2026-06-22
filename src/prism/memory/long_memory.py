"""长期记忆仓库：分层存储 + embedding 语义检索。

职责：
- commit        写入 Fact（路由 → embedding → jsonl → 内存）
- retrieve      embedding cosine 检索
- promote_from  编排提取 → dedup → commit（提取逻辑在 extractor.py）

不属于：
- 提取逻辑（提取 prompt、正则、JSON 解析在 extractor.py）
- 对话历史（SessionMemory）

分层存储：
  ~/.prism/
  ├── global.jsonl                    scope="global" 的 fact
  └── projects/{cwd}.jsonl            scope="project" 的 fact
路由：user.* tag → global；其它 → project
"""

from __future__ import annotations

import re
from datetime import datetime, UTC
from pathlib import Path
from typing import TYPE_CHECKING

from prism.compression import TruncationStrategy
from prism.schemas.memory.long_memory import Fact, FactTag, LongMemory, resolve_scope

from .extractor import _extract_remembered, _llm_extract, extract_facts_from  # noqa: F401  re-export

if TYPE_CHECKING:
    from .short_memory import SessionMemory


# ============================================================================
# LongTermMemory
# ============================================================================

class LongTermMemory(LongMemory):
    """长期记忆仓库：分层存储 + embedding 语义检索。

    继承 schemas.memory.LongMemory（路径、adapter、内存列表）。
    本类负责：构造时加载、commit、retrieve、promote_from。
    """

    def __init__(
        self,
        cwd: Path | str,
        embedding,
        global_dir: Path | str | None = None,
        max_chars: int = 2000,
    ) -> None:
        super().__init__(cwd=cwd, embedding=embedding, global_dir=global_dir, max_chars=max_chars)
        self._global = _load_jsonl(self._global_path)
        self._project = _load_jsonl(self._project_path)

    # ---- 写入 -------------------------------------------------------

    def commit(self, fact: Fact) -> None:
        """写入 fact：路由 → embedding → jsonl → 内存。"""
        fact.scope = resolve_scope(fact.tags)
        fact.created_at = datetime.now(UTC)
        if fact.embedding is None:
            fact.embedding = self._embedding.embed_one(fact.content)

        path = self._global_path if fact.scope == "global" else self._project_path
        _append_jsonl(path, fact)

        if fact.scope == "global":
            self._global.append(fact)
        else:
            self._project.append(fact)

    # ---- 检索 -------------------------------------------------------

    def retrieve(self, query: str, top_k: int = 5) -> list[Fact]:
        """embedding 语义检索，返回 top_k 条（按 cosine 降序）。"""
        candidates = self._global + self._project
        if not candidates:
            return []

        q_vec = self._embedding.embed_one(query)
        scored: list[tuple[float, Fact]] = []
        for f in candidates:
            if f.embedding is None:
                continue
            sim = _cosine(q_vec, f.embedding)
            if sim <= 0:
                continue
            scored.append((sim, f))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [f for _, f in scored[:top_k]]

    # ---- 拼装 -------------------------------------------------------

    def get_for_request(self, query: str, top_k: int = 5) -> str:
        """检索 → 序列化 → 截断。"""
        facts = self.retrieve(query, top_k=top_k)
        if not facts:
            return ""
        lines = [f.to_prompt_line() for f in facts]
        text = "\n".join(lines)
        return TruncationStrategy().compress(text, max_chars=self._max_chars)

    # ---- 短期 → 长期 ------------------------------------------------

    def promote_from(
        self,
        session: "SessionMemory",
        llm,
    ) -> int:
        """从 session 提取 fact 并写入仓库。返回写入条数。

        1. 正则扫"记住 X"（extractor）
        2. LLM 抽取其它 fact（extractor）
        3. dedup + commit
        """
        # 1. 正则
        new_facts = _extract_remembered(session)

        # 2. LLM
        llm_facts = _llm_extract(session, llm)
        new_facts.extend(llm_facts)

        # 3. dedup
        existing = {_content_hash(f.content) for f in self._global + self._project}
        deduped: list[Fact] = []
        seen: set[str] = set()
        for f in new_facts:
            h = _content_hash(f.content)
            if h in existing or h in seen:
                continue
            seen.add(h)
            deduped.append(f)

        # 4. commit
        for f in deduped:
            self.commit(f)
        return len(deduped)

    # ---- 类属性别名（导出兼容）--------------------------------------

    Fact = Fact
    FactTag = FactTag
    LongMemory = LongMemory


# ============================================================================
# 持久化
# ============================================================================

def _load_jsonl(path: Path) -> list[Fact]:
    """从 jsonl 加载 Fact 列表。"""
    if not path.exists():
        return []
    facts: list[Fact] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        facts.append(Fact.model_validate_json(line))
    return facts


def _append_jsonl(path: Path, fact: Fact) -> None:
    """追加一行 jsonl。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path), "a", encoding="utf-8") as f:
        f.write(fact.model_dump_json() + "\n")


# ============================================================================
# 数学工具
# ============================================================================

def _cosine(a: list[float], b: list[float]) -> float:
    """cosine 相似度。"""
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _content_hash(content: str) -> str:
    """content 去重 key（统一大小写 + 空白）。"""
    return re.sub(r"\s+", " ", content.strip().lower())


__all__ = [
    "Fact",
    "FactTag",
    "LongMemory",
    "LongTermMemory",
    "extract_facts_from",
]
