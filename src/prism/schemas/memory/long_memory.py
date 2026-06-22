"""长期记忆数据契约（schemas.memory 层）。

含两块：
- LongMemory     长期记忆仓库的数据契约（路径、adapter、内存事实列表）
- Fact           长期记忆里的"一条事实"
- FactTag        固定 tag 表（LLM 抽取 prompt 强制 LLM 从中选）
- resolve_scope  根据 tags 派生 scope 的工具

行为（commit / retrieve / promote_from / extract_facts_from）归
prism.memory.LongTermMemory，本模块只声明数据格式。
"""

from __future__ import annotations

import uuid
from datetime import datetime, UTC
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Optional

from pydantic import Field

from prism.schemas.base import PrismBaseModel

if TYPE_CHECKING:
    from prism.schemas.embedding_base import BaseEmbeddingAdapter


# ============================================================================
# 路径工具（数据初始化需要）
# ============================================================================


def _safe_cwd_name(cwd: Path) -> str:
    """cwd 路径转 safe filename（跨平台，避免 \\ / : * 等特殊字符）。

    例：f:\\program\\Prism → F__program_Prism
        /home/user/proj-1 → _home_user_proj-1
    """
    s = str(cwd.resolve())
    s = s.replace("\\", "_").replace("/", "_").replace(":", "_")
    s = s.strip("_")
    return s or "root"


def _new_id() -> str:
    """生成 fact id。"""
    return f"fact_{uuid.uuid4().hex[:12]}"


def _now_utc() -> datetime:
    return datetime.now(UTC)


# ============================================================================
# scope 路由（Fact 自身的派生属性，不归 LongMemory）
# ============================================================================


def resolve_scope(tags: list[str]) -> Literal["global", "project"]:
    """根据 tags 派生 scope。

    规则：含 ``user.*`` 标签 → global（用户级，跨项目）
         其余              → project（项目级，隔离噪声）
    """
    if any(t.startswith("user.") for t in tags):
        return "global"
    return "project"


# ============================================================================
# Tag taxonomy（LLM 抽取 prompt 强制 LLM 从中选；正则"记住"也用 USER_EXPLICIT）
# ============================================================================


class FactTag:
    """固定 tag 表。LLM 抽取 prompt 强制 LLM 从中选。"""

    USER_PREFERENCE    = "user.preference"     # 用户偏好/习惯（永久）
    USER_PROFILE       = "user.profile"        # 用户身份/背景（长）
    USER_EXPLICIT      = "user.explicit"       # 用户主动"记住 X"（永久）
    PROJECT_DECISION   = "project.decision"    # 项目级技术决策（永久）
    PROJECT_CONSTRAINT = "project.constraint"  # 项目硬约束（永久）
    TASK_CONTEXT       = "task.context"        # 当前任务上下文（短）
    FACT_CORRECTION    = "fact.correction"     # 用户纠正过的错误（长）

    ALL: list[str] = [
        USER_PREFERENCE, USER_PROFILE, USER_EXPLICIT,
        PROJECT_DECISION, PROJECT_CONSTRAINT,
        TASK_CONTEXT, FACT_CORRECTION,
    ]


# ============================================================================
# Fact（长期记忆里的"一条事实"）
# ============================================================================


class Fact(PrismBaseModel):
    """一条值得长期记的事实。

    字段设计：jsonl 和 milvus 共用同一 schema。
    - v0（jsonl）：所有字段都持久化
    - v1（milvus）：id 主键、content/tags 索引、scope 做 partition_key、embedding 向量索引
    """

    id: str = ""                                            # 主键，__init__ 时自动填
    content: str                                            # 事实文本
    tags: list[str] = []                                    # 至少一个，从 FactTag.ALL 里选
    scope: Literal["global", "project"] = "project"         # 由 tags 派生，未显式给时自动算
    source_session: str = ""                                # 来源会话标识
    created_at: datetime = Field(default_factory=_now_utc)  # 时间戳
    embedding: Optional[list[float]] = None                 # embedding-3 2048-dim，commit 时填

    def __init__(self, **data):
        # 1. 自动填 id
        if not data.get("id"):
            data["id"] = _new_id()
        # 2. 自动从 tags 派生 scope（如未显式给出）
        if "tags" in data and "scope" not in data:
            data["scope"] = resolve_scope(data["tags"])
        super().__init__(**data)

    def to_prompt_line(self) -> str:
        """渲染为 prompt 中的一行：- [tag1,tag2] content"""
        tags_str = ",".join(self.tags)
        return f"- [{tags_str}] {self.content}"


# ============================================================================
# LongMemory（长期记忆仓库的数据契约）
# ============================================================================


class LongMemory:
    """长期记忆数据契约（无行为，行为归 prism.memory.LongTermMemory）。

    字段：
    - 路径   : _global_path / _project_path
    - adapter: _embedding
    - 配置   : _max_chars
    - 内存   : _global / _project

    路径计算 + 内存事实列表初始化是"数据初始化"，不是"行为"；
    加载已有数据（读 jsonl）属于行为，归 prism.memory.LongTermMemory。
    """

    def __init__(
        self,
        cwd: Path | str,
        embedding: "BaseEmbeddingAdapter",
        global_dir: Path | str | None = None,   # 默认 ~/.prism
        max_chars: int = 2000,
    ) -> None:
        self._embedding: "BaseEmbeddingAdapter" = embedding
        cwd_path = Path(cwd)
        base = Path(global_dir) if global_dir else Path.home() / ".prism"
        self._global_path: Path = base / "global.jsonl"
        self._project_path: Path = base / "projects" / f"{_safe_cwd_name(cwd_path)}.jsonl"
        self._max_chars: int = max_chars

        # 确保目录存在（数据契约初始化）
        self._global_path.parent.mkdir(parents=True, exist_ok=True)
        self._project_path.parent.mkdir(parents=True, exist_ok=True)

        # 内存事实列表（先空，由 memory.LongTermMemory 加载）
        self._global: list[Fact] = []
        self._project: list[Fact] = []


__all__ = [
    "LongMemory",
    "Fact",
    "FactTag",
    "resolve_scope",
]
