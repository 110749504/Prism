"""git_commit 工具定义。"""

import subprocess
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...schemas.tools import ToolDefinition


class GitCommitParams(BaseModel):
    """git_commit 入参。"""

    message: str = Field(..., min_length=1, description="commit message")
    add_all: bool = Field(
        default=True,
        description="提交前是否自动 git add -A（默认 True）",
    )
    allow_empty: bool = Field(
        default=False,
        description="是否允许空提交（--allow-empty）",
    )


class GitCommitTool(ToolDefinition):
    """git commit：创建一次提交。"""

    name: str = "git_commit"
    description: str = (
        "创建一个 git 提交。\n"
        "默认先执行 `git add -A` 再 commit；可设置 add_all=False 跳过。\n"
        "返回 dict: {exit_code, stdout, stderr}。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: GitCommitParams.model_json_schema())
    risky: bool = True
    examples: list[str] = [
        'git_commit(message="fix: handle empty workspace snapshot")',
        'git_commit(message="docs: update README", add_all=False)',
    ]
    params_model: ClassVar[type[BaseModel]] = GitCommitParams

    def __call__(self, params: GitCommitParams) -> dict[str, Any]:
        if params.add_all:
            add_result = subprocess.run(
                ["git", "add", "-A"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            if add_result.returncode != 0:
                return {
                    "exit_code": add_result.returncode,
                    "stdout": add_result.stdout,
                    "stderr": f"git add failed: {add_result.stderr}",
                }

        cmd = ["git", "commit", "-m", params.message]
        if params.allow_empty:
            cmd.append("--allow-empty")

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        return {
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }