"""代码审计数据契约。

ReviewResult —— 子代理 ReviewerAgent 的审计输出格式。
由主 agent 调 "audit" 薄壳工具触发，审计结果经 format_for_tool_result()
渲染为可读文本，通过 ToolResultBlock 回传给主 LLM。
"""

from __future__ import annotations

import re

from prism.schemas.base import PrismBaseModel


class ReviewResult(PrismBaseModel):
    """代码审计结果。"""

    has_issues: bool = False
    summary: str = ""                             # 一句话总结
    findings: list[str] = []                      # 发现的问题列表

    def format_for_tool_result(self) -> str:
        """渲染为可读文本，供 ToolResultBlock.content 使用。

        与 PlanBlock.render_for_prompt() 同一设计思想：
        数据对象自己负责渲染，工具层只做调用。
        """
        lines: list[str] = []
        lines.append(f"审计结果：{'发现问题' if self.has_issues else '未发现问题'}")
        if self.summary:
            lines.append(f"摘要：{self.summary}")
        if self.findings:
            lines.append("发现：")
            for i, finding in enumerate(self.findings, 1):
                lines.append(f"  {i}. {finding}")
        return "\n".join(lines)


# ============================================================================
# 解析函数
# ============================================================================


def parse_review_response(text: str) -> ReviewResult:
    """从 LLM 回复中提取 <review> 块，解析为 ReviewResult。

    支持容错：如果 LLM 输出格式不完整，尽量提取已有信息。
    """
    # 提取 summary
    summary_match = re.search(r"<summary>(.*?)</summary>", text, re.DOTALL)
    summary = summary_match.group(1).strip() if summary_match else ""

    # 提取 findings
    findings: list[str] = []
    findings_block = re.search(r"<findings>(.*?)</findings>", text, re.DOTALL)
    if findings_block:
        raw_findings = re.findall(
            r"<finding[^>]*>(.*?)</finding>",
            findings_block.group(1),
            re.DOTALL,
        )
        for f in raw_findings:
            cleaned = f.strip()
            if cleaned:
                findings.append(cleaned)

    # 提取 has_issues
    has_issues_match = re.search(r"<has_issues>(.*?)</has_issues>", text, re.DOTALL)
    if has_issues_match:
        has_issues = has_issues_match.group(1).strip().lower() == "true"
    else:
        # 兜底：有 findings 就认为有问题
        has_issues = len(findings) > 0

    return ReviewResult(
        has_issues=has_issues,
        summary=summary,
        findings=findings,
    )


__all__ = ["ReviewResult", "parse_review_response"]
