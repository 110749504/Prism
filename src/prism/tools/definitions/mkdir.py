"""mkdir 工具定义：创建目录（含父目录，已存在不报错）。"""

from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...schemas.tools import ToolDefinition


class MkdirParams(BaseModel):
    """mkdir 入参。"""

    path: str = Field(..., description="要创建的目录路径（相对工作区）")


class MkdirTool(ToolDefinition):
    """创建目录。"""

    name: str = "mkdir"
    description: str = (
        "创建一个目录（含父目录）。\n"
        "若目录已存在则不报错（幂等）。\n"
        "非高危：建空目录无破坏性。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: MkdirParams.model_json_schema())
    risky: bool = False
    examples: list[str] = [
        'mkdir(path="src/api/v2/handlers")',
    ]
    params_model: ClassVar[type[BaseModel]] = MkdirParams

    def __call__(self, params: MkdirParams) -> dict[str, Any]:
        p = Path(params.path)
        p.mkdir(parents=True, exist_ok=True)
        return {"path": str(p), "created": not p.exists() or p.is_dir()}
