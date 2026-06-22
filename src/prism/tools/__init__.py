"""Prism 工具模块。

工具 = 继承 `ToolDefinition` 的可调用类，参数用 Pydantic Model 约束。
`ToolRegistry` 负责注册、查找；`ToolCallValidator` 做 4 步前置校验。
"""

from .definitions import (
    BUILTIN_TOOLS,
    CREATE_FILE,
    MKDIR,
    READ_FILE,
    RUN_COMMAND,
    SEARCH_CODE,
    STR_REPLACE,
    AuditParams,
    AuditTool,
    CreateFileParams,
    CreateFileTool,
    MkdirParams,
    MkdirTool,
    ReadFileParams,
    ReadFileTool,
    RunCommandParams,
    RunCommandTool,
    SearchCodeParams,
    SearchCodeTool,
    SearchHit,
    StrReplaceParams,
    StrReplaceTool,
    create_all_tools,
    create_builtin_registry,
    create_full_registry,
)
from .executor import ToolExecutor
from .registry import ToolRegistry
from .validation import (
    ToolCallValidator,
    auto_approve,
    stdin_prompter,
    validate_params,
)

__all__ = [
    # 核心类
    "ToolRegistry",
    "ToolExecutor",
    "ToolCallValidator",
    "validate_params",
    "stdin_prompter",
    "auto_approve",
    # 注册入口
    "BUILTIN_TOOLS",
    "READ_FILE",
    "SEARCH_CODE",
    "STR_REPLACE",
    "RUN_COMMAND",
    "CREATE_FILE",
    "MKDIR",
    "create_all_tools",
    "create_builtin_registry",
    "create_full_registry",
    # 工具类
    "ReadFileParams",
    "ReadFileTool",
    "SearchCodeParams",
    "SearchCodeTool",
    "SearchHit",
    "StrReplaceParams",
    "StrReplaceTool",
    "RunCommandParams",
    "RunCommandTool",
    "CreateFileParams",
    "CreateFileTool",
    "MkdirParams",
    "MkdirTool",
    "AuditParams",
    "AuditTool",
]
