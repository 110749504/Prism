"""create_file 工具定义：创建新文件（连同父目录）。"""

import subprocess
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...schemas.tools import ToolDefinition


class CreateFileParams(BaseModel):
    """create_file 入参。"""

    path: str = Field(..., description="相对工作区的文件路径")
    content: str = Field(default="", description="文件内容（UTF-8）")


class CreateFileTool(ToolDefinition):
    """创建新文件。"""

    name: str = "create_file"
    description: str = (
        "创建新文件（连同父目录）。\n"
        "若文件已存在则报错（避免误覆盖）。\n"
        "非高危：创建新文件无破坏性。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: CreateFileParams.model_json_schema())
    risky: bool = False
    examples: list[str] = [
        'create_file(path="src/utils.py", content="def add(a, b):\\n    return a + b\\n")',
    ]
    params_model: ClassVar[type[BaseModel]] = CreateFileParams

    def __call__(self, params: CreateFileParams) -> dict[str, Any]:
        p = Path(params.path)
        if p.exists():
            raise FileExistsError(f"file already exists: {p}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(params.content, encoding="utf-8")
        subprocess.run(
            ["git", "add", "--", params.path],
            capture_output=True,
            timeout=10,
            encoding="utf-8",
            errors="replace",
        )
        return {"path": str(p), "size": len(params.content)}
