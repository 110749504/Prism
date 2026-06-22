"""工具执行器：4 步校验 + 转换 + 执行，一站式。

职责（每次 execute 一条 call）：
1. ToolCallValidator.validate(call)        —— 4 步合一校验
2. 校验失败 → _validation_to_block()       —— 转 ToolResultBlock(is_error=True)
3. 校验通过 → tool(type(tool).params_model(**sanitized_args))
4. 异常 → ToolResultBlock(is_error=True, content=str(exc))
5. 成功 → ToolResultBlock(is_error=False, content=output)

返回永远是 ToolResultBlock，loop 不用感知 ValidationResult。
"""

from prism.adapters.base import ToolCall
from prism.schemas.messages import ToolResultBlock
from prism.schemas.tools import ValidationResult

from .registry import ToolRegistry
from .validation import Prompter, ToolCallValidator, stdin_prompter


# ---------------------------------------------------------------------------
# 内部转换：ValidationResult → ToolResultBlock
# ---------------------------------------------------------------------------
# ValidationResult 是 runtime 控制流的判据，ToolResultBlock 是发回 LLM 的消息。
# 两者是不同边界，转换放在执行器里最自然：
#   - validator 不该知道 ToolResultBlock
#   - loop 也不该知道 ValidationResult
#   - 唯一需要同时感知两者的就是 executor
# ---------------------------------------------------------------------------


def _validation_to_block(
    call: ToolCall,
    result: ValidationResult,
) -> ToolResultBlock:
    """把校验失败的 ValidationResult 转成发回 LLM 的 ToolResultBlock。

    仅内部使用，valid=True 时抛 ValueError 防止误用。
    """
    if result.valid:
        raise ValueError(
            "_validation_to_block 只接收 valid=False 的结果；"
            "valid=True 应走 tool(params) 路径"
        )
    return ToolResultBlock(
        type="tool_result",
        tool_use_id=call.call_id,
        content="; ".join(result.errors),
        is_error=True,
    )


# ---------------------------------------------------------------------------
# ToolExecutor
# ---------------------------------------------------------------------------


class ToolExecutor:
    """工具执行器：4 步校验 + 转换 + 执行，返回 ToolResultBlock。

    内部持有 ToolCallValidator，对外只暴露 execute(call) 一个入口。
    loop 完全不用感知 ValidationResult 与转换逻辑。
    """

    def __init__(
        self,
        registry: ToolRegistry,
        prompter: Prompter | None = None,
    ) -> None:
        self._registry = registry
        # 4 步合一校验器：risky 工具在 validator 内部弹提示
        self._validator = ToolCallValidator(registry, prompter=prompter or stdin_prompter)

    def execute(self, call: ToolCall) -> ToolResultBlock:
        """执行一条工具调用（含 4 步校验 + 失败转 error block + 真去调 tool）。

        Returns:
            ToolResultBlock（成功或异常均返回，由 is_error 区分）
        """
        # 1. 4 步校验
        result = self._validator.validate(call)
        if not result.valid:
            return _validation_to_block(call, result)

        # 2. 拿 tool（validator 已保证存在；保险一次）
        tool = self._registry.get(call.name)
        if tool is None:
            return ToolResultBlock(
                type="tool_result",
                tool_use_id=call.call_id,
                content=f"unknown tool: {call.name!r}",
                is_error=True,
            )

        # 3. 调 tool
        try:
            params = type(tool).params_model(**result.sanitized_args)
            output = tool(params)
        except Exception as exc:  # noqa: BLE001
            return ToolResultBlock(
                type="tool_result",
                tool_use_id=call.call_id,
                content=f"{type(exc).__name__}: {exc}",
                is_error=True,
            )
        return ToolResultBlock(
            type="tool_result",
            tool_use_id=call.call_id,
            content=str(output),
            is_error=False,
        )


__all__ = ["ToolExecutor"]
