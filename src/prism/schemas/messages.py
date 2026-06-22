"""消息相关 Schema。

定义 Agent 与模型、工具之间的消息格式。
替代原 Prism 中混用的 dict 和 dataclass。
"""

import json
from typing import Annotated, Any, Literal, Union

from pydantic import Field, field_validator

from .base import PrismBaseModel


# ---------------------------------------------------------------------------
# Content blocks
# ---------------------------------------------------------------------------
# 这里我们是使用文本块的格式去构建消息，类似于anthropic的格式，之后可以向后兼容多模态
# 这是为了兼容function call以及tool工具的注册



class TextBlock(PrismBaseModel):
    """纯文本内容块。"""

    type: Literal["text"] = "text"
    text: str


class ToolUseBlock(PrismBaseModel):
    """Assistant 发起的工具调用块。

    出现在 assistant 消息的 content 列表中，表示模型决定调用某个工具。
    """

    type: Literal["tool_use"] = "tool_use"
    id: str
    name: str
    input: dict[str, Any] = Field(default_factory=dict)


class ToolResultBlock(PrismBaseModel):
    """工具执行结果块。

    出现在 user 消息的 content 列表中（废弃 'tool' 角色后的新位置），
    将工具输出回传给模型。
    """

    type: Literal["tool_result"] = "tool_result"
    tool_use_id: str
    content: str
    is_error: bool = False


ContentBlock = Annotated[
    Union[TextBlock, ToolUseBlock, ToolResultBlock],
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# ChatMessage
# ---------------------------------------------------------------------------


class ChatMessage(PrismBaseModel):
    """单条聊天消息。

    - role: 只保留最基础的三种对话角色
      （user / assistant / system），彻底抛弃 "tool" 这个特定厂商的角色。
    - content: 升级为 Block 列表，同时兼容纯字符串输入
      （通过 validator 转换）。
    """

    role: Literal["user", "assistant", "system"]
    content: Union[str, list[ContentBlock]] = ""

    @field_validator("content", mode="before")
    @classmethod
    def _coerce_content(cls, v: Any) -> Any:
        """将纯字符串 content 归一化为 TextBlock 列表。"""
        if isinstance(v, str):
            return [TextBlock(text=v)]
        return v

    @classmethod
    def from_user(cls, content: str) -> "ChatMessage":
        """从用户输入创建消息。"""
        return cls(role="user", content=content)

    @classmethod
    def from_assistant(cls, content: str) -> "ChatMessage":
        """从助手输出创建消息。"""
        return cls(role="assistant", content=content)

    def to_prompt_line(self) -> str:
        """渲染为 prompt 中的一行：`[role] content`。

        - TextBlock: 原文本（换行 → 字面 \\n）
        - ToolUseBlock: `<tool_use {name} {json_args}>`
        - ToolResultBlock: `<tool_result> {content}`
        """
        role = self.role
        if isinstance(self.content, str):
            return f"[{role}] {_one_line(self.content)}"

        parts: list[str] = []
        for blk in self.content:
            if isinstance(blk, TextBlock):
                parts.append(_one_line(blk.text))
            elif isinstance(blk, ToolUseBlock):
                args = json.dumps(blk.input, ensure_ascii=False, sort_keys=True)
                parts.append(f"<tool_use {blk.name} {args}>")
            elif isinstance(blk, ToolResultBlock):
                label = "<tool_result (ERROR)>" if blk.is_error else "<tool_result>"
                parts.append(f"{label} {_one_line(blk.content)}")
            else:
                raise NotImplementedError(f"to_prompt_line 不支持块类型 {type(blk).__name__}")
        return f"[{role}] {' '.join(parts)}"


def _one_line(s: str) -> str:
    """换行 → 字面 \\n（单行 + 不丢换行信息）。"""
    return s.replace("\r\n", "\n").replace("\n", "\\n")
