"""Anthropic 兼容适配器。

Anthropic 的 prompt cache 需要显式标记 cache_control。
并且在head中需要指定高版本才行（不过我们不管）

我们实现的功能有：
- prompt cache 命中
- 原生 function calling 支持
- 重试指数退避（这个不用管，知道是request请求就行）

为方便理解，我们没有做过多的防御性编程和拓展接口
- function calling和prompt cache默认支持
- 默认为一次请求一次回复，信息截取到text直接return，非SSE模式

由于我们自定义的message与anthropic的message非常相似，建议先看anthropic再看openai
"""

import json
import time
from typing import Any

import requests
from requests.exceptions import ConnectionError, HTTPError, RequestException, Timeout

from prism.adapters.base import ToolCall
from prism.schemas.prompts import PromptSections
from prism.schemas.tools import ToolDefinition

from .base import BaseModelAdapter, ModelResponse, TokenUsage

ANTHROPIC_COMPATIBLE_USER_AGENT = "prism/0.1"


class AnthropicCompatibleAdapter(BaseModelAdapter):
    """Anthropic 兼容适配器。

    支持 /messages 接口，包括 prompt cache 语义和原生 function calling。
    """

    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: str | None = None,
        temperature: float | None = None,
        timeout: int = 300,
    ):
        super().__init__(model, temperature, timeout)
        self.base_url = self._normalize_base_url(base_url)
        self.api_key = api_key

    @staticmethod
    def _normalize_base_url(base_url: str) -> str:
        base = str(base_url).rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        return base

    def complete(
        self,
        prompt: PromptSections,
        max_tokens: int,
    ) -> ModelResponse:
        """调用 Anthropic 兼容 /messages 接口。

        Args:
            prompt: 分层 prompt（工具定义在 prompt.tools 中；
            max_tokens: 最大输出 token 数
        """
        payload = self._build_payload(prompt, max_tokens)
        headers = self._build_headers()
        body_text = self._send_request(payload, headers)
        return self._parse_response(body_text)

    def _build_payload(
        self,
        prompt: PromptSections,
        max_tokens: int,
    ) -> dict[str, Any]:
        """构建 Anthropic 请求 payload。

        PromptSections.render() 已做 XML 包裹 + 序列化，
        adapter 只负责转换为 Anthropic 特定的 system block 格式。
        """
        sys_parts, user_text = prompt.render()
        system_blocks = [
            {"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}
            for text in sys_parts
        ]
        messages = [{"role": "user", "content": user_text}]

        return {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "system": system_blocks,
            "tools": [
                self._convert_tool_to_anthropic(tool) for tool in prompt.tools
            ],
            **({"temperature": self.temperature} if self.temperature is not None else {}),
        }

    @staticmethod
    def _convert_tool_to_anthropic(tool: ToolDefinition) -> dict[str, Any]:
        """将 ToolDefinition 转换为 Anthropic 格式。

        Anthropic 格式：{"name": ..., "description": ..., "input_schema": ...}
        """
        return {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.parameters,
        }

    def _build_headers(self) -> dict[str, str]:
        """构建请求头。"""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": ANTHROPIC_COMPATIBLE_USER_AGENT,
            "anthropic-version": "2024-07-22",
        }
        if self.api_key:
            headers["x-api-key"] = self.api_key
        return headers

    def _send_request(self, payload: dict, headers: dict) -> str:
        """发送 HTTP 请求（带重试）。"""
        url = self.base_url + "/messages"
        attempts = 3

        for attempt in range(attempts):
            try:
                resp = requests.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )
                resp.raise_for_status()
                return resp.text

            except HTTPError as e:
                status_code = e.response.status_code if e.response else 0
                body = e.response.text if e.response else ""
                if status_code >= 500 and attempt < attempts - 1:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise RuntimeError(
                    f"Anthropic request failed with HTTP {status_code}: {body}"
                ) from e

            except (ConnectionError, Timeout) as e:
                if attempt < attempts - 1:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise RuntimeError(
                    f"Could not reach Anthropic backend. Base URL: {self.base_url}"
                ) from e

            except RequestException as e:
                if attempt < attempts - 1:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"Anthropic request failed: {e}") from e

        raise RuntimeError("Unexpected: all retry attempts exhausted")

    def _parse_response(self, body_text: str) -> ModelResponse:
        """解析 Anthropic 响应。"""
        try:
            raw = json.loads(body_text)
        except json.JSONDecodeError as e:
            raise RuntimeError("Anthropic returned non-JSON response") from e

        if "error" in raw:
            raise RuntimeError(f"Anthropic error: {raw['error']}")

        text = self._extract_text(raw)
        tool_calls = self._extract_tool_calls(raw)
        usage = self._extract_usage(raw)

        return ModelResponse(
            text=text,
            tool_calls=tool_calls,
            usage=usage,
            raw_response=raw,
            model=self.model,
        )

    @staticmethod
    def _extract_text(data: dict) -> str:
        """从 Anthropic 响应中提取文本。"""
        content = data["content"]
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item["type"] == "text":
                    return item["text"]
        elif isinstance(content, str):
            return content

        if "completion" in data:
            completion = data["completion"]
            if isinstance(completion, str):
                return completion

        return ""

    @staticmethod
    def _extract_tool_calls(data: dict) -> list[ToolCall]:
        """从 Anthropic 响应中提取工具调用。"""
        tool_calls = []

        content = data["content"]
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item["type"] == "tool_use":
                    tool_calls.append(ToolCall(
                        name=item["name"],
                        args=item["input"] if "input" in item else {},
                        call_id=item["id"] if "id" in item else "",
                    ))

        return tool_calls

    @staticmethod
    def _extract_usage(data: dict) -> TokenUsage:
        """提取 token 使用信息。"""
        usage = data["usage"]

        return TokenUsage(
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            total_tokens=usage["total_tokens"],
        )
