"""内置工具定义。

暴露 9 个工具类与它们的预实例化单例。
注册与执行由上层 prism.tools 统一管理。
"""

from __future__ import annotations

from .audit import AuditParams, AuditTool
from .create_file import CreateFileParams, CreateFileTool
from .git_commit import GitCommitParams, GitCommitTool
from .mkdir import MkdirParams, MkdirTool
from .plan import PlanParams, PlanTool
from .read_file import ReadFileParams, ReadFileTool
from .run_command import RunCommandParams, RunCommandTool
from .search_code import SearchCodeParams, SearchCodeTool, SearchHit
from .str_replace import StrReplaceParams, StrReplaceTool

# 无依赖工具单例
READ_FILE = ReadFileTool()
SEARCH_CODE = SearchCodeTool()
STR_REPLACE = StrReplaceTool()
RUN_COMMAND = RunCommandTool()
CREATE_FILE = CreateFileTool()
MKDIR = MkdirTool()
GIT_COMMIT = GitCommitTool()

# 7 个无依赖工具（git_add 已隐式集成到写工具中）
BUILTIN_TOOLS: list = [
    READ_FILE, SEARCH_CODE, STR_REPLACE, RUN_COMMAND, CREATE_FILE, MKDIR,
    GIT_COMMIT,
]


def create_all_tools(
    planner_agent: "PlannerAgent | None" = None,
    reviewer_agent: "ReviewerAgent | None" = None,
) -> list:
    """创建全部 9 个工具（包括需要子代理的 PlanTool 和 AuditTool）。
    
    子代理内部从 settings 创建自己的 LLM 实例。
    可传入已有的 planner_agent / reviewer_agent 以复用实例。
    
    Args:
        planner_agent: 已有的 PlannerAgent 实例（None 则自动创建）
        reviewer_agent: 已有的 ReviewerAgent 实例（None 则自动创建）
    
    Returns:
        包含 9 个工具实例的列表
    """
    from prism.agents.planner import PlannerAgent
    from prism.agents.reviewer import ReviewerAgent
    
    # 创建子代理（如未传入则自动创建）
    if planner_agent is None:
        planner_agent = PlannerAgent()
    if reviewer_agent is None:
        reviewer_agent = ReviewerAgent()
    
    # 创建需要子代理的工具
    plan_tool = PlanTool(planner_agent)
    audit_tool = AuditTool(reviewer_agent)
    
    # 返回全部 9 个工具
    return BUILTIN_TOOLS + [plan_tool, audit_tool]


def create_builtin_registry():
    """创建包含 6 个无依赖工具的注册表。"""
    from ..registry import ToolRegistry
    return ToolRegistry(BUILTIN_TOOLS)


def create_full_registry(
    planner_agent: "PlannerAgent | None" = None,
    reviewer_agent: "ReviewerAgent | None" = None,
) -> ToolRegistry:
    """创建包含全部 9 个工具的注册表。
    
    Args:
        planner_agent: 已有的 PlannerAgent 实例（None 则自动创建）
        reviewer_agent: 已有的 ReviewerAgent 实例（None 则自动创建）
    """
    from ..registry import ToolRegistry
    tools = create_all_tools(planner_agent=planner_agent, reviewer_agent=reviewer_agent)
    return ToolRegistry(tools)


__all__ = [
    # 工具类
    "ReadFileParams", "ReadFileTool",
    "SearchCodeParams", "SearchCodeTool", "SearchHit",
    "StrReplaceParams", "StrReplaceTool",
    "RunCommandParams", "RunCommandTool",
    "CreateFileParams", "CreateFileTool",
    "MkdirParams", "MkdirTool",
    "AuditParams", "AuditTool",
    "PlanParams", "PlanTool",
    "GitCommitParams", "GitCommitTool",
    # 单例
    "READ_FILE", "SEARCH_CODE", "STR_REPLACE",
    "RUN_COMMAND", "CREATE_FILE", "MKDIR",
    "GIT_COMMIT",
    # 列表
    "BUILTIN_TOOLS",
    # 工厂函数
    "create_all_tools",
    "create_builtin_registry",
    "create_full_registry",
]
