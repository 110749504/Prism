"""read_file 工具定义。

工具 = 继承 ToolDefinition 的类，可调用 (`__call__`)。
参数用 Pydantic Model 表达，自动派生 JSON Schema。
"""

from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...schemas.tools import ToolDefinition


class ReadFileParams(BaseModel):
    """read_file 入参。"""

    path: str = Field(..., description="相对工作区的文件路径，例如 'src/api/server.py'")
    start_line: int | None = Field(default=None, ge=0, description="起始行号（0-based, 含）")
    end_line: int | None = Field(default=None, ge=0, description="结束行号（0-based, exclusive）")


class ReadFileTool(ToolDefinition):
    """读取工作区内指定文件的内容。"""

    name: str = "read_file"
    description: str = (
        "读取工作区内指定文件的内容。\n"
        "返回字符串形式的文件内容（UTF-8）。可指定起止行号实现局部读取。\n"
        "禁止用于读取目录或二进制文件。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: ReadFileParams.model_json_schema())
    risky: bool = False
    examples: list[str] = [
        'read_file(path="README.md")',
        'read_file(path="src/prism/adapters/base.py", start_line=0, end_line=50)',
    ]
    # 用于参数校验
    params_model: ClassVar[type[BaseModel]] = ReadFileParams

    def __call__(self, params: ReadFileParams) -> str:
        text = Path(params.path).read_text(encoding="utf-8")
        if params.start_line is None and params.end_line is None:
            return text
        lines = text.splitlines()
        return "\n".join(lines[params.start_line or 0 : params.end_line or len(lines)])
