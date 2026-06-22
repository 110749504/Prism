"""OpenAI 兼容适配器。

支持 OpenAI 官方 API 和兼容 /responses 接口的后端。

逻辑有点绕，主要是因为openai其实还有一种新格式就是这个responses接口
以及我们自定义的message格式主要借鉴的是anthropic的格式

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

OPENAI_COMPATIBLE_USER_AGENT = "prism/0.1"


class OpenAICompatibleAdapter(BaseModelAdapter):
    """OpenAI 兼容适配器。

    自动检测后端类型：
    - deepseek → /chat/completions（消息格式）
    - 其他（openai 等）→ /responses（新版 API）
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
        self._use_chat_api = "deepseek" in str(base_url).lower()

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
        """调用 OpenAI 兼容 /responses 接口。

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
        """构建请求 payload（自动选择 /responses 或 /chat/completions 格式）。"""
        if self._use_chat_api:
            return self._build_chat_payload(prompt, max_tokens)
        return self._build_responses_payload(prompt, max_tokens)

    def _build_chat_payload(
        self,
        prompt: PromptSections,
        max_tokens: int,
    ) -> dict[str, Any]:
        """构建 /chat/completions 格式 payload（DeepSeek 等兼容后端）。"""
        sys_parts, user_text = prompt.render()
        system_text = "\n\n".join(sys_parts) if sys_parts else ""

        messages: list[dict[str, Any]] = []
        if system_text:
            messages.append({"role": "system", "content": system_text})
        if user_text:
            messages.append({"role": "user", "content": user_text})

        return {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "tools": [
                self._convert_tool_to_openai(tool) for tool in prompt.tools
            ],
            **({"temperature": self.temperature} if self.temperature is not None else {}),
        }

    def _build_responses_payload(
        self,
        prompt: PromptSections,
        max_tokens: int,
    ) -> dict[str, Any]:
        """构建 /responses 格式 payload（OpenAI 新版 API）。"""
        sys_parts, user_text = prompt.render()
        developer_text = "\n\n".join(sys_parts) if sys_parts else ""

        input_messages: list[dict[str, Any]] = []
        if developer_text:
            input_messages.append({"role": "developer", "content": developer_text})

        if user_text:
            input_messages.append({
                "role": "user",
                "content": [{"type": "input_text", "text": user_text}],
            })

        return {
            "model": self.model,
            "input": input_messages,
            "max_output_tokens": max_tokens,
            "tools": [
                self._convert_tool_to_openai(tool) for tool in prompt.tools
            ],
            **({"temperature": self.temperature} if self.temperature is not None else {}),
        }

    @staticmethod
    def _convert_tool_to_openai(tool: ToolDefinition) -> dict[str, Any]:
        """将 ToolDefinition 转换为 OpenAI function 格式。

        OpenAI 格式：{"type": "function", "function": {name, description, parameters}}
        """
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
        }

    def _build_headers(self) -> dict[str, str]:
        """构建请求头。"""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": OPENAI_COMPATIBLE_USER_AGENT,
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _send_request(self, payload: dict, headers: dict) -> str:
        """发送 HTTP 请求（带重试）。"""
        endpoint = "/chat/completions" if self._use_chat_api else "/responses"
        url = self.base_url + endpoint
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
                    f"OpenAI request failed with HTTP {status_code}: {body}"
                ) from e

            except (ConnectionError, Timeout) as e:
                if attempt < attempts - 1:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise RuntimeError(
                    f"Could not reach OpenAI backend. Base URL: {self.base_url}"
                ) from e

            except RequestException as e:
                if attempt < attempts - 1:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"OpenAI request failed: {e}") from e

        raise RuntimeError("Unexpected: all retry attempts exhausted")

    def _parse_response(self, body_text: str) -> ModelResponse:
        """解析 OpenAI 响应。"""
        try:
            raw = json.loads(body_text)
        except json.JSONDecodeError as e:
            raise RuntimeError("OpenAI returned non-JSON response") from e

        if "error" in raw:
            raise RuntimeError(f"OpenAI error: {raw['error']}")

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
        """从 OpenAI /responses 响应中提取文本。

        Responses API 格式：output 数组中包含 output_text 或 message 类型的块。
        """
        if "output" in data:
            for item in data["output"]:
                if item["type"] == "message":
                    for content in item["content"]:
                        if content["type"] == "output_text":
                            return content["text"]
                elif item["type"] == "output_text":
                    return item["text"]

        if "choices" in data and data["choices"]:
            message = data["choices"][0]["message"]
            content = message["content"]
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                for item in content:
                    if isinstance(item, dict) and "text" in item:
                        return item["text"]

        return ""

    @staticmethod
    def _extract_tool_calls(data: dict) -> list[ToolCall]:
        """从 OpenAI /responses 响应中提取工具调用。

        Responses API 格式：output 数组中包含 function_call 类型的块。
        """
        tool_calls = []

        # /responses 接口格式
        if "output" in data:
            for item in data["output"]:
                if item["type"] == "function_call":
                    args = item["arguments"]
                    if isinstance(args, str):
                        args = json.loads(args)
                    tool_calls.append(ToolCall(
                        name=item["name"],
                        args=args,
                        call_id=item["call_id"] if "call_id" in item else "",
                    ))

        # /chat/completions 接口格式（兼容旧格式）
        if "choices" in data and data["choices"]:
            message = data["choices"][0]["message"]
            if "tool_calls" in message:
                for tc in message["tool_calls"]:
                    if tc["type"] == "function":
                        func = tc["function"]
                        args = json.loads(func["arguments"]) if isinstance(func["arguments"], str) else func["arguments"]
                        tool_calls.append(ToolCall(
                            name=func["name"],
                            args=args,
                            call_id=tc["id"] if "id" in tc else "",
                        ))

        return tool_calls

    @staticmethod
    def _extract_usage(data: dict) -> TokenUsage:
        """提取 token 使用信息。"""
        usage = data["usage"]

        input_tokens = usage["input_tokens"] if "input_tokens" in usage else usage["prompt_tokens"]
        output_tokens = usage["output_tokens"] if "output_tokens" in usage else usage["completion_tokens"]
        total_tokens = usage["total_tokens"]

        input_details = usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
        cached_tokens = int(input_details["cached_tokens"]) if "cached_tokens" in input_details else 0

        return TokenUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            cached_tokens=cached_tokens,
            cache_hit=cached_tokens > 0,
        )
