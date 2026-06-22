"""工作区快照数据契约。

字段语义、字段类型——归这里。
不依赖 git 行为（行为归 prism/workspace/snapshot.py）。

本模块的字段都是"快照视角"：每个字段是 LLM 在 prompt 里看到的一段文本，
不是结构化目录树。LLM 不需要解析 tree 字符串——它直接阅读就行。
"""

from __future__ import annotations

from prism.schemas.base import PrismBaseModel


class WorkspaceSnapshot(PrismBaseModel):
    """工作区只读快照，作为 <workspace> prompt 段的内容。

    所有字段都是 git 仓库下产生的，不存在"非 git 模式"的实例。

    tree的实际输出示例：
        C:\\project/
          README.md
          pyproject.toml
          src/
            main.py
            prism/
              __init__.py
              agents/
                base.py
                reviewer.py
              ...
        ... (1 files at depth > 4 omitted)


    字段说明：
    - tree: 伪树形文件清单（git ls-files + git status ??），已按字母排序
    - key_files: 关键文件内容 {相对路径: 内容片段}，最多 3 个
    - recent_changes: git log --oneline + git status --short
    - repo_root: 工作区根目录（= git rev-parse --show-toplevel）
    - diff_unstaged: git diff（工作区 vs 暂存区）
    - diff_staged: git diff --cached（暂存区 vs HEAD）
    """

    tree: str = ""                            # 文件树（伪树形）
    key_files: dict[str, str] = {}            # 关键文件摘要 {path: content}
    recent_changes: str = ""                  # git log 输出
    repo_root: str = ""                       # 工作区根目录（= git toplevel）
    diff_unstaged: str = ""                   # 未暂存 diff（子代理审计用）
    diff_staged: str = ""                     # 已暂存 diff（子代理审计用）

    def format_for_prompt(self) -> str:
        """渲染为 prompt 中的 <workspace> 段内容。"""
        parts: list[str] = []
        if self.tree:
            parts.append(self.tree)
        if self.key_files:
            files_text = "".join(
                f"// {path}\n{content}\n\n"
                for path, content in self.key_files.items()
            )
            parts.append(files_text.rstrip())
        if self.recent_changes:
            parts.append(f"<git_status>\n{self.recent_changes}\n</git_status>")
        return "\n".join(parts)
