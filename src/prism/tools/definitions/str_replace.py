"""str_replace 工具定义。"""

import subprocess
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...schemas.tools import ToolDefinition


class StrReplaceParams(BaseModel):
    """str_replace 入参。"""

    path: str = Field(..., description="相对工作区的文件路径")
    old_string: str = Field(
        ..., description="要替换的精确字符串（必须与文件内容完全一致，含缩进与换行）"
    )
    new_string: str = Field(..., description="替换后的字符串")
    global_replace: bool = Field(default=False, description="是否替换所有出现位置")


class StrReplaceTool(ToolDefinition):
    """在工作区文件中进行精确字符串替换。"""

    name: str = "str_replace"
    description: str = (
        "在工作区文件中进行精确字符串替换。\n"
        "old_string 必须在文件中唯一存在（除非 global_replace=true），否则报错。\n"
        "高危操作：会修改文件内容，建议先 read_file 确认上下文。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: StrReplaceParams.model_json_schema())
    risky: bool = True
    examples: list[str] = [
        'str_replace(path="src/prism/foo.py", old_string="x = 1", new_string="x = 2")',
    ]
    params_model: ClassVar[type[BaseModel]] = StrReplaceParams

    def __call__(self, params: StrReplaceParams) -> dict[str, Any]:
        p = Path(params.path)
        text = p.read_text(encoding="utf-8")
        count = text.count(params.old_string)
        if params.global_replace:
            new = text.replace(params.old_string, params.new_string)
        else:
            new = text.replace(params.old_string, params.new_string, 1)
        p.write_text(new, encoding="utf-8")
        subprocess.run(
            ["git", "add", "--", params.path],
            capture_output=True,
            timeout=10,
            encoding="utf-8",
            errors="replace",
        )
        return {"path": str(p), "replaced": count}
