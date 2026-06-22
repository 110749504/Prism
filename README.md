# Prism · 模块化 AI Coding Agent

> 一个分层模块化的 AI 编程助手内核——短期/长期记忆 + 任务规划 + LLM 适配 + 工具系统。
>
> 端到端可运行，设计用于展示 agent 架构能力。

---

## 架构

```
用户输入 → CLI (REPL)
              ↓
         RuntimeLoop (主循环)
              ├─ Assembler (prompt 组装)
              ├─ Adapter (LLM 调用，OpenAI / DeepSeek / Anthropic)
              ├─ Executor (工具执行 + 4 步校验)
              ├─ SessionMemory (短期记忆 + 压缩)
              ├─ LongTermMemory (长期记忆 + embedding 检索)
              │     └─ Zhipu Embedding-3
              └─ PlannerAgent (子代理：任务拆解 + 状态追踪)
```

### 代码结构

```
src/prism/
├── schemas/           数据契约层（Pydantic，零行为）
│   ├── prompts.py         PromptSections（分层 prompt）
│   ├── messages.py        消息格式（TextBlock / ToolUseBlock / ToolResultBlock）
│   ├── plan.py            PlanBlock / PlanStep（任务规划骨架）
│   ├── review.py          ReviewResult（代码审计输出）
│   ├── tools.py           ToolDefinition / ValidationResult
│   ├── workspace.py       WorkspaceSnapshot
│   └── memory/            短期/长期记忆数据契约
│
├── memory/             记忆业务层
│   ├── short_memory.py     SessionMemory（追加 / 压缩 / 查询）
│   ├── long_memory.py      LongTermMemory（commit / retrieve / promote）
│   └── extractor.py        提取引擎（正则 + LLM 抽取长期事实）
│
├── agents/             子代理层
│   ├── base.py             BaseAgent（抽象基类）
│   ├── planner.py          PlannerAgent（任务拆解 + 状态管理）
│   └── reviewer.py         ReviewerAgent（代码审计）
│
├── adapters/           LLM 适配层
│   ├── base.py             BaseModelAdapter / ModelResponse
│   ├── openai_adapter.py   OpenAI 兼容（自动检测 /chat/completions 或 /responses）
│   ├── anthropic_adapter.py Anthropic 兼容
│   ├── zhipu_embedding.py  Zhipu Embedding-3
│   └── factory.py          适配器工厂
│
├── tools/              工具系统
│   ├── registry.py         ToolRegistry（注册/查找/导出）
│   ├── executor.py         ToolExecutor（4 步校验 + 执行 + 结果转换）
│   ├── validation.py       ToolCallValidator（防重复/高风险弹窗）
│   └── definitions/        9 个内置工具
│       ├── plan.py             任务规划
│       ├── read_file.py        读取文件
│       ├── create_file.py      创建文件
│       ├── str_replace.py      精确字符串替换
│       ├── search_code.py      代码搜索
│       ├── run_command.py      执行命令
│       ├── mkdir.py            创建目录
│       ├── git_commit.py       Git 提交
│       └── audit.py            代码审计
│
├── runtime/            编排层
│   ├── init.py              create_runtime()（一键组装）
│   ├── loop.py              RuntimeLoop（主循环）
│   └── assembler.py         Assembler（prompt 组装）
│
├── compression/        上下文压缩
│   ├── llm_summary.py       HistorySummaryStrategy（LLM 语义摘要）
│   └── truncation.py        TruncationStrategy（软截断）
│
├── workspace/          工作区快照（git 仓库）
├── config/             配置（Pydantic Settings）
└── cli.py              CLI 入口 + REPL
```

---

## 快速开始

### 1. 安装依赖

```bash
pip install pydantic pydantic-settings requests
# 长期记忆功能需要：
pip install zai-sdk
```

### 2. 配置

通过环境变量配置（或创建 `.env` 文件）：

```env
PRISM_MODEL_PROVIDER=openai          # openai / anthropic
PRISM_MODEL_NAME=deepseek-v4-pro
PRISM_BASE_URL=https://api.deepseek.com
PRISM_API_KEY=your-api-key

# 长期记忆（可选）
PRISM_EMBEDDING_PROVIDER=zhipu
PRISM_EMBEDDING_API_KEY=your-zhipu-key
```

### 3. 启动

```bash
cd your-project
set PYTHONPATH=src && python -m prism.cli    # Windows CMD
# 或
PYTHONPATH=src python -m prism.cli            # Linux / Mac
```

### 4. 使用

```
> 帮我重构 schemas 层的数据契约
> 审查一下最近提交的代码
> 记住我喜欢用 pydantic v2 的 model_validate
> exit
```

---

## 核心流程

### 主循环

```
用户请求 → RuntimeLoop.run()
  │
  ├─ 循环（最多 max_steps 轮）
  │   ├─ 压缩短期记忆（超阈值时）
  │   ├─ Assembler 组装 prompt（workspace + plan + memory + tools）
  │   ├─ LLM 调用 → ModelResponse（文本 + tool_calls）
  │   ├─ 追加消息到短期记忆
  │   ├─ 更新 plan 状态（解析 <step_done/>）
  │   ├─ 有工具调用 → 执行工具 → 结果追加 → 继续
  │   └─ 无工具调用 + plan 完成 → 终止
  │
  └─ 返回最终响应
```

### 计划系统

```
用户请求 "重构 schemas 层"
  → LLM 调用 plan 工具
    → PlannerAgent（子代理）生成 PlanBlock
  → 步骤列表注入 prompt：
    [done]      step 0: 分析结构
    [now]       step 1: 修改数据契约
    [pending]   step 2: 更新 import
  → LLM 逐步执行，完成后标记 <step_done/>
  → RuntimeLoop 追踪状态，直到全部完成
```

### 记忆系统

| 类型 | 作用 | 存储 | 压缩 |
|------|------|------|------|
| 短期记忆 | 对话历史（in-context） | 内存 | LLM 语义摘要 |
| 长期记忆 | 跨会话事实 | `~/.prism/` (jsonl) | 不压缩（检索时 top_k 截断） |

提取流程：正则扫描 "记住 X" + LLM 语义抽取 → 去重 → Embedding 向量化 → 持久化

---

## 设计原则

| 原则 | 含义 |
|------|------|
| 数据/行为分离 | schemas 只放 Pydantic 模型，业务逻辑归对应模块 |
| 依赖倒置 | schemas 不 import 业务模块；业务模块从 schemas 继承 |
| 适配器透明 | runtime 只关心 `PromptSections → ModelResponse`，不感知 OpenAI/Anthropic |
| Plan 请求级 | 计划不跨请求持久化 |
| 工具薄壳 | 复杂工具（plan/audit）内部调子代理，工具本身只做参数解析 |

---

## 关键决策

1. **长期记忆只追加不压缩** — 永久存储 + embedding 检索 + top_k 截断
2. **PromptSections 持有富类型** — 字段是 `PlanBlock`、`list[Fact]` 等对象，`render()` 统一序列化
3. **短期记忆在循环每轮开始时检查压缩** — 按消息数 + context_window 双重阈值
4. **工具校验 4 步合一** — 存在性 → Pydantic 校验 → 防重复 → 高风险弹窗
5. **CLI 管理生命周期** — git init、reset_session、长期记忆提取由 CLI 负责，runtime 不感知

---

## License

MIT
