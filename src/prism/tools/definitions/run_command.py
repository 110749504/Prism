"""run_command 工具定义。"""

import os
import subprocess
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from ...schemas.tools import ToolDefinition


class RunCommandParams(BaseModel):
    """run_command 入参。"""

    command: str = Field(..., description="要执行的 shell 命令字符串")
    cwd: str | None = Field(default=None, description="命令执行的工作目录（相对工作区）")
    timeout: int = Field(default=30, ge=1, le=600, description="超时秒数（1-600）")
    env: dict[str, str] | None = Field(default=None, description="附加的环境变量（覆盖同名）")


class RunCommandTool(ToolDefinition):
    """在工作区内执行一条 shell 命令。"""

    name: str = "run_command"
    description: str = (
        "在工作区内执行一条 shell 命令。\n"
        "返回 (exit_code, stdout, stderr)。\n"
        "高危操作：可执行任意代码，必须 human-in-the-loop 确认。"
    )
    parameters: dict[str, Any] = Field(default_factory=lambda: RunCommandParams.model_json_schema())
    risky: bool = True
    examples: list[str] = [
        'run_command(command="pytest -q tests/test_foo.py")',
        'run_command(command="git status", cwd=".")',
    ]
    params_model: ClassVar[type[BaseModel]] = RunCommandParams

    def __call__(self, params: RunCommandParams) -> dict[str, Any]:
        merged_env = {**os.environ, **(params.env or {})}
        result = subprocess.run(
            params.command,
            shell=True,
            cwd=params.cwd,
            timeout=params.timeout,
            env=merged_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return {
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
