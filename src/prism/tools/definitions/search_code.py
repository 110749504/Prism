"""search_code 工具定义。"""

import re
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...schemas.tools import ToolDefinition


class SearchCodeParams(BaseModel):
    """search_code 入参。"""

    query: str = Field(..., description="要搜索的字符串或正则表达式")
    path: str | None = Field(default=None, description="搜索起点（相对工作区），省略则从工作区根开始")
    glob: str | None = Field(default=None, description="文件 glob 过滤，例如 '*.py'")
    context_lines: int = Field(default=2, ge=0, description="命中点上下文的行数，默认 2")
    regex: bool = Field(default=False, description="是否把 query 当作正则表达式")
    max_results: int = Field(default=50, ge=1, description="最大返回条数，默认 50")


class SearchHit(BaseModel):
    """单条搜索命中。"""

    file: str
    line: int
    text: str


class SearchCodeTool(ToolDefinition):
    """在工作区内搜索代码或文本片段。"""

    name: str = "search_code"
    description: str = (
        "在工作区内搜索代码或文本片段。\n"
        "支持字面量与正则两种模式，可限制搜索目录与文件类型。\n"
        "返回形如 'path:line:matched_line' 的命中列表。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: SearchCodeParams.model_json_schema())
    risky: bool = False
    examples: list[str] = [
        'search_code(query="def complete(")',
        'search_code(query="class\\s+\\w+Adapter", path="src/prism/adapters", regex=True)',
    ]
    params_model: ClassVar[type[BaseModel]] = SearchCodeParams

    def __call__(self, params: SearchCodeParams) -> list[SearchHit]:
        base = Path(params.path or ".")
        pattern = re.compile(params.query) if params.regex else None
        hits: list[SearchHit] = []

        for fp in sorted(base.rglob(params.glob or "*")):
            if not fp.is_file():
                continue
            try:
                lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for i, line in enumerate(lines):
                matched = pattern.search(line) if pattern else params.query in line
                if not matched:
                    continue
                hits.append(SearchHit(file=str(fp), line=i, text=line))
                if len(hits) >= params.max_results:
                    return hits
        return hits
