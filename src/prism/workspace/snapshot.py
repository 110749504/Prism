"""工作区快照：当前环境的只读快照。

职责（行为层）：
- 扫描目录结构（文件树）—— 基于 `git ls-files` + `git status --porcelain`
- 读取关键文件摘要（正则匹配，非硬编码文件名）
- 调 git 取最近变更与未提交差异
- 使用 TruncationStrategy 做软截断（在语义边界切割，而非硬性按字节截断）
- 把上面这些组装成 `WorkspaceSnapshot` 数据契约（schemas/workspace.py）

**前置条件**：`cwd` 必须是 git 仓库（`git rev-parse --show-toplevel` 成功）。
否则 `capture()` 抛 RuntimeError——明确告知用户"先 git init"。

设计要点（为什么这么麻烦）：
1. Git 操作脆弱 —— 每个 subprocess 都可能超时/失败/git 不可用，需大量 try/except
2. 伪树形渲染 —— git ls-files 输出是扁平列表，要通过追踪"上一行目录前缀"
   来决定当前行需要显示多少个新目录，把排序后的扁平列表渲染成视觉树形
3. 多数据源聚合 —— 已跟踪文件、未跟踪文件、关键文件、git log、
   staged/unstaged diff 各用不同命令，需分别处理
4. 防爆保护 —— monorepo 可能几万文件，必须截断：
   MAX_TREE_ENTRIES=500, MAX_DIFF_BYTES=8000, MAX_TREE_DEPTH=4
5. 跨平台 —— Windows 路径反斜杠需统一为 /
6. 软截断 —— 使用 TruncationStrategy 在自然语言边界切割，而非硬性按字节截断

不属于：
- runtime 编排
- assembler 拼装
- memory 跨会话事实
- tools 工具调用（workspace 是主动快照，不是 LLM 调用的工具）
- 数据契约定义（`WorkspaceSnapshot` 类归 schemas/workspace.py）
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from prism.compression import TruncationStrategy
from prism.schemas.workspace import WorkspaceSnapshot


class WorkspaceSnapshotter:
    """工作区快照生成器。

    封装了 git 仓库扫描、文件树构建、关键文件摘要、变更记录等行为。
    使用前确保 cwd 是 git 仓库。

    用法：
        snapper = WorkspaceSnapshotter("/path/to/repo")
        snapshot = snapper.capture()
        diff = snapper.git_diff(staged=True)
    """

    # ------------------------------------------------------------------
    # 类级常量
    # ------------------------------------------------------------------

    # 关键文件匹配规则（正则，按优先级排序）
    # 每个元组：(正则模式, 描述, 最大读取字节数)
    KEY_FILE_RULES: list[tuple[str, str, int]] = [
        # README 类（大小写不敏感，支持 .md/.rst/.txt）
        (r"(?i)^readme\.(md|rst|txt)$", "README（项目说明）", 4096),
        # Python 项目元数据
        (r"^(pyproject\.toml|setup\.py|setup\.cfg)$", "Python 项目元数据", 2048),
        # Node 项目元数据
        (r"^package\.json$", "Node 项目元数据", 2048),
        # Rust 项目元数据
        (r"^Cargo\.toml$", "Rust 项目元数据", 2048),
        # Go 项目元数据
        (r"^go\.(mod|sum)$", "Go 项目元数据", 1024),
        # 忽略规则
        (r"^\.gitignore$", "忽略规则", 512),
        # Python 入口
        (r"^(src/)?(main|app|run)\.py$", "Python 入口", 1024),
        # Python 包标记
        (r"^(src/)?__init__\.py$", "Python 包标记", 512),
        # JS/TS 入口
        (r"^(src/)?(index|main|app)\.(js|ts|jsx|tsx)$", "JS/TS 入口", 1024),
    ]

    MAX_TREE_DEPTH: int = 4
    MAX_TREE_ENTRIES: int = 500
    MAX_DIFF_BYTES: int = 8000

    # ------------------------------------------------------------------
    # 构造与验证
    # ------------------------------------------------------------------

    def __init__(self, cwd: str | None = None) -> None:
        self._root = cwd or __import__("os").getcwd()
        if not self._is_git_repo():
            raise RuntimeError(
                f"workspace capture requires a git repository at {self._root!r}. "
                f"Run `git init` in this directory (or a parent) first."
            )
        self._truncator = TruncationStrategy()
        # 计算 git toplevel（用于路径过滤：只显示 cwd 下的文件，而非整个仓库）
        self._repo_root = self._get_repo_root()

    @staticmethod
    def _run(cmd, **kw) -> subprocess.CompletedProcess:
        """跨平台子进程调用（统一 UTF-8 编码）。"""
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            **kw,
        )

    def _get_repo_root(self) -> str:
        """获取 git 仓库根目录。"""
        try:
            result = self._run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=self._root,
                timeout=5,
            )
            if result.returncode == 0:
                return result.stdout.strip().replace("\\", "/")
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            pass
        return self._root

    @property
    def root(self) -> str:
        """返回工作区根目录（cwd）。"""
        return self._root

    # ------------------------------------------------------------------
    # 公共方法
    # ------------------------------------------------------------------

    def capture(self) -> WorkspaceSnapshot:
        """扫描工作区，生成一次快照。"""
        return WorkspaceSnapshot(
            tree=self._build_tree(),
            key_files=self._summarize_key_files(),
            recent_changes=self._git_log(),
            repo_root=self._root,
            diff_unstaged=self.git_diff(staged=False),
            diff_staged=self.git_diff(staged=True),
        )

    def git_diff(self, *, staged: bool = False, commit: str | None = None) -> str:
        """取 diff，使用软截断在语义边界切割。"""
        try:
            if commit is not None:
                cmd = ["git", "show", commit, "--stat", "--patch"]
            elif staged:
                cmd = ["git", "diff", "--cached"]
            else:
                cmd = ["git", "diff"]
            result = self._run(
                cmd,
                cwd=self._root,
                timeout=15,
            )
            if result.returncode == 0:
                return self._truncator.compress(result.stdout, max_chars=self.MAX_DIFF_BYTES)
        except (subprocess.TimeoutExpired, OSError):
            pass
        return ""

    # ------------------------------------------------------------------
    # 内部实现
    # ------------------------------------------------------------------

    def _is_git_repo(self) -> bool:
        """判断 cwd 是否在 git 仓库内。"""
        try:
            result = self._run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=self._root,
                timeout=5,
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return False

    def _build_tree(self) -> str:
        """构建文件树字符串（伪树形）：已跟踪 + 未跟踪。

        如果 cwd 是 git 仓库的子目录，只显示该子目录内的文件，
        文件路径相对于 cwd（而非仓库根）。
        """
        lines: list[str] = [f"{self._root}/"]

        # 计算需剥离的前缀（cwd 是子目录时）
        repo_root_norm = self._repo_root.replace("\\", "/")
        cwd_norm = self._root.replace("\\", "/")
        strip_prefix = ""
        if cwd_norm != repo_root_norm and cwd_norm.startswith(repo_root_norm + "/"):
            strip_prefix = cwd_norm[len(repo_root_norm) + 1:] + "/"

        tracked = self._get_tracked_files()
        untracked = self._get_untracked_files()

        shown = 0
        last_prefix: list[str] = []
        deep_skipped = 0

        for f in tracked:
            if shown >= self.MAX_TREE_ENTRIES:
                lines.append(f"... (truncated, total {len(tracked)} tracked files)")
                break
            # 剥离仓库根前缀，以 cwd 为基准显示
            f_norm = f.replace("\\", "/")
            if strip_prefix and f_norm.startswith(strip_prefix):
                f_norm = f_norm[len(strip_prefix):]
            parts = f_norm.split("/")
            depth = len(parts) - 1
            if depth > self.MAX_TREE_DEPTH:
                deep_skipped += 1
                continue

            common = 0
            limit = min(len(last_prefix), depth)
            while common < limit and last_prefix[common] == parts[common]:
                common += 1

            for i in range(common, depth):
                indent = "  " * (i + 1)
                lines.append(f"{indent}{parts[i]}/")

            indent = "  " * (depth + 1)
            lines.append(f"{indent}{parts[-1]}")

            last_prefix = parts[:-1]
            shown += 1

        if deep_skipped > 0:
            lines.append(
                f"... ({deep_skipped} files at depth > {self.MAX_TREE_DEPTH} omitted)"
            )

        if untracked:
            lines.append("")
            lines.append("# Untracked files (git status ??):")
            for f in untracked[:20]:
                lines.append(f"  + {f}")
            if len(untracked) > 20:
                lines.append(f"  ... (+{len(untracked) - 20} more)")

        return "\n".join(lines) if len(lines) > 1 else f"{self._root}/\n(empty)"

    def _get_tracked_files(self) -> list[str]:
        """获取已跟踪文件列表（仅 cwd 下的文件，而非整个仓库）。

        如果 cwd 是 git 仓库的子目录，只返回该子目录内的文件。
        """
        try:
            # 计算 cwd 相对于 git 仓库根的路径
            repo_root = self._repo_root.replace("\\", "/")
            cwd_norm = self._root.replace("\\", "/")
            rel_root = ""
            if cwd_norm != repo_root and cwd_norm.startswith(repo_root + "/"):
                rel_root = cwd_norm[len(repo_root) + 1:]
            
            if rel_root:
                # 只列出子目录内的文件
                result = self._run(
                    ["git", "ls-files", "--full-name", rel_root],
                    cwd=repo_root,
                    timeout=10,
                )
            else:
                result = self._run(
                    ["git", "ls-files"],
                    cwd=self._root,
                    timeout=10,
                )
            if result.returncode == 0:
                return sorted(result.stdout.splitlines())
        except (subprocess.TimeoutExpired, OSError):
            pass
        return []

    def _get_untracked_files(self) -> list[str]:
        """获取未跟踪文件列表（git status --porcelain）。"""
        try:
            result = self._run(
                ["git", "status", "--porcelain", "--untracked-files=normal"],
                cwd=self._root,
                timeout=10,
            )
            untracked: list[str] = []
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    if line.startswith("?? "):
                        untracked.append(line[3:])
                    if len(untracked) >= 50:
                        break
            return untracked
        except (subprocess.TimeoutExpired, OSError):
            return []

    def _summarize_key_files(self) -> dict[str, str]:
        """读取关键文件内容（正则匹配 + 软截断）。"""
        found: dict[str, str] = {}
        root_path = Path(self._root)

        # 扫描根目录下的一级文件
        root_files: list[Path] = []
        try:
            root_files = [p for p in root_path.iterdir() if p.is_file()]
        except OSError:
            pass

        # 按正则规则匹配
        for pattern, desc, max_bytes in self.KEY_FILE_RULES:
            regex = re.compile(pattern)
            for candidate in root_files:
                name = candidate.relative_to(root_path).as_posix()
                if regex.match(name) and candidate.is_file():
                    try:
                        content = candidate.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
                    # 软截断
                    content = self._truncator.compress(content, max_chars=max_bytes)
                    found[name] = content
                    if len(found) >= 3:
                        break
            if len(found) >= 3:
                break

        return found

    def _git_log(self) -> str:
        """取最近 20 条 commit + 未提交变更。"""
        parts: list[str] = []

        try:
            result = self._run(
                ["git", "log", "--oneline", "-n", "20"],
                cwd=self._root,
                timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                parts.append("## Recent commits:")
                parts.append(result.stdout.rstrip())
        except (subprocess.TimeoutExpired, OSError):
            pass

        try:
            result = self._run(
                ["git", "status", "--short"],
                cwd=self._root,
                timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                parts.append("")
                parts.append("## Uncommitted changes:")
                parts.append(result.stdout.rstrip())
        except (subprocess.TimeoutExpired, OSError):
            pass

        return "\n".join(parts) if parts else "(no git history)"


__all__ = [
    "WorkspaceSnapshotter",
    "WorkspaceSnapshot",
]