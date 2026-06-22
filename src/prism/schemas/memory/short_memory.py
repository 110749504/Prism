"""短期记忆数据契约（schemas.memory 层）。

只持有字段（配置 + 标识 + 运行时状态），行为归 prism.memory.SessionMemory。

字段：
- 配置   : max_recent, max_summary_chars
- 标识   : session_id
- 运行时 : _messages, _early_summary, _strategy
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from prism.schemas.compression import CompressionStrategy
    from prism.schemas.messages import ChatMessage


def _new_session_id() -> str:
    return f"sess_{uuid.uuid4().hex[:12]}"


class ShortMemory:
    """短期记忆数据契约（无行为，行为归 prism.memory.SessionMemory）。"""

    def __init__(
        self,
        max_recent: int = 5,
        max_summary_chars: int = 2000,
        session_id: str | None = None,
    ) -> None:
        # 配置
        self._max_recent: int = max_recent
        self._max_summary_chars: int = max_summary_chars
        # 标识
        self.session_id: str = session_id or _new_session_id()
        # 运行时状态
        self._messages: list[ChatMessage] = []
        self._early_summary: str = ""
        self._strategy: Optional["CompressionStrategy"] = None


__all__ = ["ShortMemory"]
