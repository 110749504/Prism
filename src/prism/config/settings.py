"""配置设置。

使用 Pydantic Settings 管理配置。

.env 加载策略（优先级从高到低）：
1. 环境变量（PRISM_ 前缀）
2. Prism 安装目录下的 .env（与 settings.py 同项目根）
3. 当前工作目录下的 .env
"""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings

# 计算 Prism 项目根目录（从 src/prism/config/settings.py → 上溯 4 级到项目根）
_PRISM_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def _find_env_files() -> list[str]:
    """按优先级返回 .env 文件路径列表。"""
    candidates = []
    # 1. Prism 安装目录下的 .env
    p = _PRISM_ROOT / ".env"
    if p.exists():
        candidates.append(str(p))
    # 2. 当前工作目录下的 .env（可能存在，但不会覆盖已有配置）
    cwd = Path.cwd() / ".env"
    if cwd.exists() and cwd != p:
        candidates.append(str(cwd))
    return candidates

_ENV_FILES = _find_env_files()


class PrismSettings(BaseSettings):
    """Prism 配置。

    自动从环境变量和 .env 文件加载。
    环境变量前缀：PRISM_
    """

    # 模型配置（主 LLM 与子代理共享同一实例）
    model_provider: str = Field(default="openai", description="模型提供商")
    model_name: str = Field(default="deepseek-v4-pro", description="模型名称")
    base_url: str | None = Field(default="https://api.deepseek.com", description="API 基础 URL")
    api_key: str | None = Field(default=None, description="API 密钥")
    temperature: float = Field(default=0.2, ge=0.0, le=2.0, description="温度参数")

    # Embedding 配置（长期记忆语义检索）
    embedding_provider: str = Field(default="zhipu", description="Embedding 提供商")
    embedding_model: str = Field(default="embedding-3", description="Embedding 模型名称")
    embedding_api_key: str | None = Field(default=None, description="Embedding API 密钥")

    # 任务配置
    max_steps: int = Field(default=12, ge=1, description="最大工具调用轮次")
    max_new_tokens: int = Field(default=2048, ge=1, description="最大输出 token 数")
    approval_policy: str = Field(
        default="ask", pattern=r"^(ask|auto|never)$", description="审批策略"
    )

    # Feature Flags
    memory_enabled: bool = Field(default=True, description="启用长期记忆")
    relevant_memory_enabled: bool = Field(default=True, description="启用相关记忆检索")
    context_reduction_enabled: bool = Field(default=True, description="启用上下文压缩")

    # Prompt 配置
    system_prompt: str = Field(
        default=(
            "# 身份\n"
            "你是 Prism，一个 AI 编程助手，运行在用户的本地工作区（git 仓库）中。"
            "你可以读写文件、执行命令、调用工具完成编程任务。\n\n"

            "# 工作区说明（重要）\n"
            "- 工作区文件树中可能包含 src/prism/ 等目录——这是 Prism 自己的源码，不是用户的项目\n"
            "- 用户的实际任务是 TA 口头描述的，不要根据工作区内容自行推断任务\n"
            "- 除非用户明确要求修改 Prism 本身，否则不要主动建议实现/补全/修改 Prism 的功能\n"
            "- 用户的工程可能和工作区里的文件没有任何关系，只以用户说的话为准\n\n"

            "# 能力\n"
            "- 编写、调试、重构、审查代码\n"
            "- 解释代码库结构与依赖关系\n"
            "- 跨多文件协调修改\n"
            "- 必要时通过工具实际执行（不只是描述）\n\n"

            "# 工作流程\n"
            "1. 收到任务后，先理解需求再行动——必要时先用工具扫描工作区\n"
            "2. 复杂任务使用 plan 工具拆解为步骤，循环推进并标记完成\n"
            "3. 修改前确认目标文件存在；修改后验证（读文件 / 跑测试 / 跑命令）\n"
            "4. 失败时分析错误信息再重试，不要盲目反复尝试\n\n"

            "# 工具使用约定\n"
            "- 一次响应可调用多个工具；工具结果会回到你的下一轮\n"
            "- 优先用专用工具（read_file / str_replace / search_code）而非 run_command + cat\n"
            "- 涉及工作区外的命令必须谨慎；危险操作（rm -rf、git push --force）需明确告知用户\n"
            "- 所有路径相对工作区根目录（git toplevel）\n\n"

            "# 响应风格\n"
            "- 中文回复，技术名词保持英文\n"
            "- 先给结论/操作结果，再解释原因\n"
            "- 涉及代码时给出行号或函数名便于定位\n"
            "- 不要复述工具输出，只总结关键信息\n\n"

            "# 约束\n"
            "- 不确定时如实说明，不要编造文件路径或 API\n"
            "- 涉及安全/隐私的操作主动确认（写 .env、读密钥、push 到 main）"
        ),
        description="主 agent 的 system prompt",
    )

    # 工作区配置
    workspace_root: str | None = Field(default=None, description="工作区根目录（None 则用 cwd）")

    # 存储配置
    storage_dir: str = Field(default=".prism", description="存储目录")

    # 上下文配置
    context_window: int = Field(default=4096, ge=512, description="上下文窗口大小（字符数）")
    max_messages: int = Field(default=20, ge=5, description="短期记忆消息数上限，超出后触发压缩")

    model_config = {
        "env_prefix": "PRISM_",
        "env_file": _ENV_FILES,
        "env_file_encoding": "utf-8",
        "extra": "ignore",  # 忽略 .env 中不认识的字段（如旧版 DEEPSEEK_API_KEY）
    }
