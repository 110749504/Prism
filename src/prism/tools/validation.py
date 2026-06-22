"""工具校验模块。

本模块只做**结构校验 + 4 步前置校验**，不做任何业务逻辑（业务逻辑属于工具 `__call__`）。

4 步前置校验封装在 `ToolCallValidator.validate(call)` 中：

  1. 工具是否存在       — registry.get(call.name)
  2. 参数校验（Pydantic）— 工具类声明的 params_model 做字段类型/范围/必填校验
  3. 是否与上次重复     — 比对"上一次成功校验的 call"与当前 call（防模型陷入死循环）
  4. 高风险弹提示       — risky=True 时调用 prompter 让用户确认（默认走 stdin）

4 步全部通过才返回 `ValidationResult(valid=True, ...)`，任一失败立即返回 `valid=False + errors`。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from prism.adapters.base import ToolCall
from prism.schemas.tools import ValidationResult

from .registry import ToolRegistry


# ---------------------------------------------------------------------------
# Layer 1: 纯结构校验（Pydantic）
# ---------------------------------------------------------------------------


def validate_params(
    params_model: type[BaseModel],
    args: dict[str, Any],
) -> ValidationResult:
    """使用工具声明的 Pydantic 模型校验入参（结构层：类型/范围/必填）。

    Args:
        params_model: 工具类上声明的 `params_model`（Pydantic BaseModel 子类）
        args: LLM 解析出的工具调用参数（dict）

    Returns:
        ValidationResult:
            - valid=True  -> sanitized_args 是 Pydantic dump 后的干净 dict
            - valid=False -> errors 是逐条错误信息
    """
    try:
        instance = params_model.model_validate(args)
    except ValidationError as exc:
        return ValidationResult(
            valid=False,
            errors=[str(err) for err in exc.errors()],
        )
    return ValidationResult(
        valid=True,
        sanitized_args=instance.model_dump(),
    )


# ---------------------------------------------------------------------------
# 高风险弹提示（Prompter）
# ---------------------------------------------------------------------------


Prompter = Callable[[ToolCall], bool]
"""弹提示函数签名。返回 True 放行，False 拒绝。"""


def stdin_prompter(call: ToolCall) -> bool:
    """默认 prompter：向 stdin 询问 y/n。

    生产环境/交互式运行使用。CI / 测试场景应换成 `auto_approve` 或自定义。
    """
    print(f"\n[risky] 即将执行高危工具: {call.name}")
    print(f"        参数: {call.args}")
    try:
        ans = input("        是否继续？[y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans in ("y", "yes")


def auto_approve(call: ToolCall) -> bool:
    """自动放行 prompter：用于 CI / 单元测试 / 已知安全的开发环境。"""
    return True


# ---------------------------------------------------------------------------
# 4 步合一: ToolCallValidator
# ---------------------------------------------------------------------------


def _dedup_key(call: ToolCall) -> tuple[str, frozenset]:
    """去重键：`(tool_name, frozenset(args.items()))`。
    frozenset 要求参数值可哈希；基本类型（str/int/bool/float/None）天然支持。
    """
    return (call.name, frozenset(call.args.items()))


class ToolCallValidator:
    """工具调用 4 步前置校验器。

    4 步：
      1. 工具是否存在         — registry.get(call.name)
      2. 参数校验（Pydantic） — validate_params
      3. 是否与上次重复       — 当前 call 与"上一次成功校验的 call"完全相同则拒绝
                                （防模型陷入"循环重试同一个无果动作"）
      4. 高风险弹提示         — tool.risky=True 时调用 prompter；非 risky 跳过

    Args:
        registry: 工具注册表
        prompter: 弹提示函数；None 时使用 stdin_prompter（生产默认）
                  测试/CI 可传 auto_approve 或自定义

    状态：
        仅记录"上一次成功校验的 call 哈希"。不做滚动窗口。
    """

    def __init__(
        self,
        registry: ToolRegistry,
        prompter: Prompter | None = None,
    ) -> None:
        self._registry = registry
        self._prompter: Prompter = prompter or stdin_prompter
        # 上一次成功校验的 call 哈希；为 None 表示还没有
        self._last: tuple[str, frozenset] | None = None

    # ---------------- 入口 ----------------

    def validate(self, call: ToolCall) -> ValidationResult:
        """依次执行 4 步前置校验，任一失败立即返回。

        Returns:
            ValidationResult:
                - valid=True  -> sanitized_args 是 Pydantic dump 后的 dict
                - valid=False -> errors 是错误列表
        """
        # 1. 工具是否存在
        tool = self._registry.get(call.name)
        if tool is None:
            return ValidationResult(
                valid=False,
                errors=[f"unknown tool: {call.name!r}"],
            )

        # 2. 参数校验（Pydantic）
        params_model: type[BaseModel] | None = getattr(type(tool), "params_model", None)
        if params_model is None:
            return ValidationResult(
                valid=False,
                errors=[f"tool {call.name!r} 未声明 params_model，无法校验"],
            )
        struct = validate_params(params_model, call.args)
        if not struct.valid:
            return struct

        # 3. 是否与上次重复
        key = _dedup_key(call)
        if self._last is not None and self._last == key:
            return ValidationResult(
                valid=False,
                errors=[
                    f"工具 {call.name!r} 与上一次调用完全相同 (args={dict(self._last[1])}),"
                    "请换一个角度解决问题（例如调整参数 / 选用其他工具）"
                ],
            )

        # 4. 高风险弹提示
        if getattr(tool, "risky", False):
            if not self._prompter(call):
                return ValidationResult(
                    valid=False,
                    errors=[f"用户拒绝执行高危工具 {call.name!r}"],
                )

        # 全部通过：记入"上一次"
        self._last = key
        return ValidationResult(valid=True, sanitized_args=struct.sanitized_args)

    # ---------------- 辅助 ----------------

    def reset_last(self) -> None:
        """清空"上一次"记录。供 agent loop 跨任务或人工 review 后重置。"""
        self._last = None


__all__ = [
    "validate_params",
    "stdin_prompter",
    "auto_approve",
    "ToolCallValidator",
]
