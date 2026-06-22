"""长期记忆提取引擎：从短期记忆中抽取值得长期记的 Fact。

和仓库（long_memory.py）解耦：只负责"提取什么"，不负责"写哪里"。
- 正则："记住 X"（快，零 API）
- LLM：语义抽取（一次 API）
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from prism.schemas.memory.long_memory import Fact, FactTag
from prism.schemas.prompts import PromptSections

if TYPE_CHECKING:
    from prism.adapters.base import BaseModelAdapter
    from .short_memory import SessionMemory

# ============================================================================
# 正则："记住 X"
# ============================================================================

_REMEMBER_PATTERNS: list[re.Pattern] = [
    re.compile(r"记住[，：:。]?\s*(?P<content>.+)"),
    re.compile(r"记一下[，：:。]?\s*(?P<content>.+)"),
    re.compile(r"别忘了[，：:。]?\s*(?P<content>.+)"),
    re.compile(r"记下[来]?[，：:。]?\s*(?P<content>.+)"),
    re.compile(r"please\s+remember\b\s*[:，,。]?\s*(?P<content>.+)", re.IGNORECASE),
    re.compile(r"remember\s+that\b\s*[:，,。]?\s*(?P<content>.+)", re.IGNORECASE),
    re.compile(r"remember\b\s*[:，,。]\s*(?P<content>.+)", re.IGNORECASE),
]


def _extract_remembered(session: "SessionMemory") -> list[Fact]:
    """扫 user 消息，正则匹配"记住"模式 → USER_EXPLICIT fact。"""
    results: list[Fact] = []
    for msg in session.get_messages():
        if msg.role != "user":
            continue
        text = msg.content if isinstance(msg.content, str) else _blocks_to_text(msg.content)
        for pat in _REMEMBER_PATTERNS:
            m = pat.search(text)
            if m:
                content = m.group("content").strip()
                if content and len(content) <= 500:
                    results.append(Fact(
                        content=content,
                        tags=[FactTag.USER_EXPLICIT],
                        source_session=session.session_id,
                    ))
                break
    return results


def _blocks_to_text(blocks) -> str:
    """ChatMessage block 列表 → 纯文本。"""
    parts: list[str] = []
    for blk in blocks:
        if hasattr(blk, "text"):
            parts.append(blk.text)
        elif hasattr(blk, "content"):
            parts.append(blk.content)
    return " ".join(parts)


# ============================================================================
# LLM 抽取
# ============================================================================

_EXTRACT_SYSTEM = (
    "你是一个长期记忆抽取助手。"
    "从给定的对话历史中，抽取值得跨会话记住的事实。"
    "按以下 JSON schema 输出（只输出 JSON，不要解释）：\n"
    "{\n"
    '  "user.preference":   ["用户偏好/习惯"],\n'
    '  "user.profile":      ["用户身份/背景"],\n'
    '  "project.decision":  ["项目级技术决策"],\n'
    '  "project.constraint": ["项目硬约束"],\n'
    '  "task.context":      ["当前任务上下文"],\n'
    '  "fact.correction":   ["纠正过的错误"]\n'
    "}\n"
    "不要重复对话里已经临时确认的细节，"
    "只保留下次新会话开启时仍有价值的事实。"
)


def _llm_extract(
    session: "SessionMemory",
    llm: "BaseModelAdapter",
) -> list[Fact]:
    """调 LLM 一次，从 session 抽取 fact 列表。"""
    history = session.get_for_request()
    prompt = PromptSections(
        system=_EXTRACT_SYSTEM,
        current_request=f"请从以下对话历史中抽取长期记忆：\n\n{history}",
    )
    resp = llm.complete(prompt=prompt, max_tokens=2000)
    return _parse_llm_json(resp.text, session.session_id)


def _parse_llm_json(text: str, session_id: str) -> list[Fact]:
    """解析 LLM 返回的 JSON。剥掉可能的 markdown fence。"""
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```\s*$", "", s)
    data = json.loads(s)

    facts: list[Fact] = []
    for tag, items in data.items():
        if tag not in FactTag.ALL:
            continue
        for item in items:
            facts.append(Fact(
                content=item,
                tags=[tag],
                source_session=session_id,
            ))
    return facts


# ============================================================================
# 顶层函数：仅提取，不写仓库
# ============================================================================

def extract_facts_from(
    session: "SessionMemory",
    llm: "BaseModelAdapter",
) -> list[Fact]:
    """从 session 抽取 fact 列表，不调 commit（调用方决定何时写）。"""
    extracted = _extract_remembered(session)
    extracted.extend(_llm_extract(session, llm))
    return extracted


__all__ = ["extract_facts_from"]
