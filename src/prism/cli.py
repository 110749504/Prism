"""CLI 入口模块。

职责：
- 启动时检查 / 初始化 git 仓库
- 渲染 ASCII logo
- 创建 runtime 环境（一次性）
- REPL 循环：接收用户输入 → 调 runtime → 输出结果 → 提取长期记忆
- 用户输入 exit / quit 时退出

生命周期管理（CLI 负责，runtime 不感知）：
- 每轮对话前：reset_session() 清理短期记忆
- 每轮对话后：promote_from() 提取长期记忆

不属于：
- 单次请求的编排（属于 runtime）
- Prompt 组装、LLM 调用、工具执行
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from prism.config.settings import PrismSettings
from prism.runtime.init import create_runtime
from prism.schemas.embedding_base import BaseEmbeddingAdapter


# ============================================================================
# Logo
# ============================================================================

LOGO = r"""
  ██████╗ ██████╗ ██╗███████╗███╗   ███╗
  ██╔══██╗██╔══██╗██║██╔════╝████╗ ████║
  ██████╔╝██████╔╝██║███████╗██╔████╔██║
  ██╔═══╝ ██╔══██╗██║╚════██║██║╚██╔╝██║
  ██║     ██║  ██║██║███████║██║ ╚═╝ ██║
  ╚═╝     ╚═╝  ╚═╝╚═╝╚══════╝╚═╝     ╚═╝
"""

TAGLINE = "Prism — 本地 AI 编程助手  v0.1"
EXIT_COMMANDS = frozenset({"exit", "quit", "q", ":q"})


# ============================================================================
# Embedding
# ============================================================================

def _create_embedding(settings: PrismSettings) -> BaseEmbeddingAdapter | None:
    """根据配置创建 embedding 适配器。

    仅支持 zhipu embedding-3；未安装 zai-sdk 时静默降级（禁用长期记忆）。
    """
    if not settings.memory_enabled:
        return None
    try:
        from prism.adapters.zhipu_embedding import ZhipuEmbeddingAdapter

        return ZhipuEmbeddingAdapter(
            api_key=settings.embedding_api_key,
            model=settings.embedding_model,
        )
    except (ImportError, ValueError) as exc:
        print(f"[prism] embedding 初始化失败 ({exc})，长期记忆已禁用。")
        return None


# ============================================================================
# Git
# ============================================================================

def _run_git(cmd, cwd: str, **kw) -> subprocess.CompletedProcess:
    """跨平台 git 调用（统一 UTF-8）。"""
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kw,
    )


def _ensure_git_repo(cwd: Path) -> bool:
    """确保 cwd 是 git 仓库，否则自动 git init。"""
    try:
        result = _run_git(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(cwd),
            timeout=5,
        )
        if result.returncode == 0:
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    # 未找到 → 自动 init
    print(f"[prism] 未检测到 git 仓库，正在 `git init` ({cwd}) ...")
    try:
        _run_git(
            ["git", "init"],
            cwd=str(cwd),
            timeout=10,
        ).check_returncode()
        print("[prism] git init 完成。")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, OSError) as exc:
        print(f"[prism] git init 失败: {exc}。部分功能不可用。")
        return False


# ============================================================================
# 长期记忆提取
# ============================================================================

def _promote_long_term(loop) -> None:
    """从本轮短期记忆中提取 fact，写入长期记忆。"""
    ltm = loop.long_term_memory
    if ltm is None:
        return
    try:
        count = ltm.promote_from(loop.session_memory, loop.llm)
        if count > 0:
            print(f"[prism] 已从本轮对话提取 {count} 条记忆。")
    except Exception:
        pass  # 提取失败不影响主流程


# ============================================================================
# REPL
# ============================================================================

def _repl(loop) -> None:
    """交互式 REPL：接收用户输入 → 调 runtime → 输出结果。"""
    while True:
        try:
            user_input = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[prism] 再见。")
            break

        if not user_input:
            continue
        if user_input.lower() in EXIT_COMMANDS:
            print("[prism] 再见。")
            break

        # 新对话前清理短期记忆
        loop.reset_session()

        # 调 runtime
        print()  # 空行分隔
        try:
            result = loop.run(user_input)
            print(result)
        except Exception as exc:
            print(f"[prism] 运行错误: {exc}")

        # 提取长期记忆
        _promote_long_term(loop)


# ============================================================================
# 主入口
# ============================================================================

def main(cwd: str | None = None) -> None:
    """CLI 主入口。

    1. 初始化 git 仓库
    2. 加载配置 → 创建 runtime
    3. 渲染 logo → 进入 REPL
    """
    work_dir = Path(cwd).resolve() if cwd else Path.cwd()

    # 1. 确保 git 仓库
    _ensure_git_repo(work_dir)

    # 2. 加载配置（workspace_root 由 CLI 传入，不从环境变量读）
    settings = PrismSettings(workspace_root=str(work_dir))

    # 3. 创建 embedding（长期记忆语义检索）
    embedding = _create_embedding(settings)

    # 4. 创建 runtime
    loop = create_runtime(settings=settings, embedding=embedding)

    # 5. 渲染 logo + 进入 REPL
    print(LOGO)
    print(TAGLINE)
    print(f"工作区: {work_dir}")
    print(f"模型: {settings.model_name} ({settings.model_provider})")
    print("输入 exit / quit / q 退出。\n")
    _repl(loop)


# ============================================================================
# 脚本入口
# ============================================================================

if __name__ == "__main__":
    main()
