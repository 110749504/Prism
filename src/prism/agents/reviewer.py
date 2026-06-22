"""代码审计：子代理 + prompt 模板。

职责：
- ReviewerAgent: 子代理，调 LLM 一次生成 ReviewResult
- prompt 模板: AUDIT_SYSTEM_PROMPT / FOCUS_PREFIX_TEMPLATE
- 解析: _parse_review_response

ReviewerAgent 被 AuditTool（薄壳工具）持有，主 LLM 通过 tool_use("audit") 间接调用。

与 planner.py 对称：
- PlannerAgent → PlanTool → PlanBlock
- ReviewerAgent → AuditTool → ReviewResult
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from prism.agents.base import BaseAgent
from prism.schemas.review import ReviewResult, parse_review_response

if TYPE_CHECKING:
    from prism.adapters.base import BaseModelAdapter


# ============================================================================
# prompt 模板
# ============================================================================

AUDIT_SYSTEM_PROMPT = (
    "你是资深代码审查专家。请对提供的代码变更进行深度审计。\n"
    "按以下维度逐一检查：\n"
    "1. 正确性 —— 逻辑错误、边界条件、空值处理\n"
    "2. 安全性 —— 注入风险、敏感信息泄露、权限校验缺失\n"
    "3. 性能   —— 不必要的循环、N+1 查询、内存泄漏隐患\n"
    "4. 可读性 —— 命名规范、注释质量、代码复杂度\n"
    "5. 可维护性 —— 模块耦合度、硬编码、测试覆盖暗示\n\n"
    "输出格式（严格遵守）：\n"
    "<review>\n"
    "<summary>一句话总结此次变更的整体质量</summary>\n"
    "<findings>\n"
    "<finding severity=\"高/中/低\" category=\"正确性/安全性/性能/可读性/可维护性\">\n"
    "问题描述与建议\n"
    "</finding>\n"
    "</findings>\n"
    "<has_issues>true/false</has_issues>\n"
    "</review>\n\n"
    "规则：\n"
    "- 仅输出 <review> 块，不要加任何额外解释\n"
    "- 如果代码完全没有问题，findings 留空，has_issues 设为 false\n"
    "- severity 只有三种：高、中、低\n"
    "- 每条 finding 必须包含 category 属性"
)

FOCUS_PREFIX_TEMPLATE = "本次审计重点关注「{focus}」相关的问题。\n\n"


# ============================================================================
# ReviewerAgent（子代理）
# ============================================================================


class ReviewerAgent(BaseAgent):
    """代码审计子代理：调 LLM 一次，生成 ReviewResult。

    被 AuditTool（薄壳工具）持有，主 LLM 通过 tool_use("audit") 间接调用。
    内部从 settings 创建自己的 LLM 实例。

    用法：
        agent = ReviewerAgent()
        result = agent.run(scope="unstaged", focus="安全")
    """

    def __init__(self) -> None:
        super().__init__()
        self._llm = self._create_llm()

    def run(
        self,
        scope: str = "unstaged",
        *,
        focus: str | None = None,
    ) -> ReviewResult:
        """执行一次代码审计。

        Args:
            scope: 审计范围 —— "staged" / "unstaged" / "last_commit"
            focus: 可选聚焦领域，如 "安全" / "性能" / "可读性"

        Returns:
            ReviewResult: 结构化的审计结果
        """
        from prism.schemas.prompts import PromptSections

        # 1. 根据 scope 获取 git diff
        diff_text = self._get_diff(scope)
        if not diff_text.strip():
            return ReviewResult(
                has_issues=False,
                summary=f"审计范围 '{scope}' 内无代码变更。",
                findings=[],
            )

        # 2. 构造审查 prompt
        system_prompt = AUDIT_SYSTEM_PROMPT
        if focus:
            system_prompt = FOCUS_PREFIX_TEMPLATE.format(focus=focus) + system_prompt

        user_prompt = (
            "请审计以下代码变更：\n\n"
            f"```diff\n{diff_text}\n```"
        )

        # 3. 调 LLM 执行审计
        prompt = PromptSections(
            system=system_prompt,
            current_request=user_prompt,
        )
        resp = self._llm.complete(prompt=prompt, max_tokens=2000)

        # 4. 解析结构化输出
        return parse_review_response(resp.text)

    # ------------------------------------------------------------------
    # 内部实现
    # ------------------------------------------------------------------

    @staticmethod
    def _get_diff(scope: str) -> str:
        """根据 scope 获取对应的 git diff 文本。

        Args:
            scope: "staged" / "unstaged" / "last_commit"

        Returns:
            diff 文本字符串

        Raises:
            ValueError: scope 非法时
        """
        from prism.workspace.snapshot import WorkspaceSnapshotter

        snapper = WorkspaceSnapshotter(".")
        if scope == "staged":
            return snapper.git_diff(staged=True)
        elif scope == "unstaged":
            return snapper.git_diff(staged=False)
        elif scope == "last_commit":
            return snapper.git_diff(staged=False, commit="HEAD")
        else:
            raise ValueError(
                f"不支持的审计范围: {scope!r}，可选值: staged / unstaged / last_commit"
            )


__all__ = ["ReviewerAgent", "AUDIT_SYSTEM_PROMPT", "FOCUS_PREFIX_TEMPLATE", "parse_review_response"]
