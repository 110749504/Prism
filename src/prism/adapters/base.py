"""模型适配器抽象基类。

定义统一的模型接口，抹平 OpenAI 和 Anthropic 的差异。

Prompt 分层设计：
- 静态层（Static）：system prompt、tools schema —— 最缓存友好
- 半静态层（Semi-static）：project_rules、workspace 文件树 —— 变化较少
- 动态层（Dynamic）：current_plan、long_term、short_term、current_request
  —— 每轮都变

适配器职责：
1. 将分层 prompt 转换为各厂商的特定格式
2. 发送 HTTP 请求
3. 解析响应为统一的 ModelResponse
4. 提取 token 使用信息（包括 cache 命中情况）
"""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import Field

from prism.schemas import PrismBaseModel
from prism.schemas.prompts import PromptSections


def _gen_call_id() -> str:
    """生成工具调用 ID。"""
    import uuid

    return f"call_{uuid.uuid4().hex[:12]}"


class ToolCall(PrismBaseModel):
    """模型发起的工具调用请求（解析自各厂商响应）。

    属于适配器层概念：聊天历史里的工具调用通过 ToolUseBlock 表达，
    而从模型响应里直接解析出来的 tool_call 用本类。
    """

    name: str
    args: dict[str, Any]
    call_id: str = Field(default_factory=lambda: _gen_call_id())


class TokenUsage(PrismBaseModel):
    """Token 使用统计。"""

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_tokens: int = 0
    cache_hit: bool = False


class ModelResponse(PrismBaseModel):
    """统一的模型响应。

    无论底层是 OpenAI 还是 Anthropic，
    都统一为这个结构返回给上层。
    """

    text: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    raw_response: dict[str, Any] = Field(default_factory=dict)
    model: str = ""


class BaseModelAdapter(ABC):
    """模型适配器抽象基类。

    所有模型后端必须实现这个接口。
    runtime 只关心：给我 PromptSections，我拿回 ModelResponse。
    """

    def __init__(self, model: str, temperature: float | None = None, timeout: int = 300):
        self.model = model
        self.temperature = temperature
        self.timeout = timeout

    @abstractmethod
    def complete(
        self,
        prompt: PromptSections,
        max_tokens: int,
    ) -> ModelResponse:
        """向模型发起一次补全请求。

        Args:
            prompt: 分层的 prompt 内容（工具定义在 prompt.tools 中；
                    短期记忆序列化为字符串放在 prompt.short_term）
            max_tokens: 最大输出 token 数

        Returns:
            ModelResponse: 统一的模型响应
        """
        ...
