# CrossBorder AI Agent Platform — 系统设计文档

> 面向 3-5 人小团队的跨境电商 AI Agent 智能运营中台
> **设计快照**: 2026-10-11；执行运行时 `runtime-v1`（历史产品版本见第二十四章）
> **设计方法论**: Palantir Ontology FDE — Ontology-first, Code-second

---

## 一、项目概览

### 版本信息

| 项目 | 值 |
| :--- | :--- |
| **当前设计快照** | 2026-10-11 / `runtime-v1`，不代表新的产品发布版本 |
| **架构模式** | Supervisor + Specialist 多 Agent 协作 + Skill 渐进式加载 + Plan-and-Execute + Replan |
| **记忆系统** | 四层记忆(Working / Episodic / Semantic / Procedural)+ 语义搜索 + 记忆整合器 + Session Handoff |
| **通信模式** | SSE 流式响应 + WebSocket 实时推送 + Prometheus 指标 |
| **检索模式** | 混合检索(BM25 + Vector + RRF 融合)+ 查询重写 + 语义分块 + CRAG 聚类 + vec0 自修复 |
| **推理链路** | 持久 Run → worker 领取 → 指代消解/分类/记忆 → 路由 → 统一 Runtime → 产物与事件 → 反馈 |
| **可观测性** | Prometheus 14+ 指标、Histograms(p50/p95/p99)、LLM 线程池监控、Agent 统计 |
| **Ontology** | Palantir 实体关系图(7 API 端点:schema / graph / relations / infer / stats / reload) |
| **Continuous Learning** | 反馈收集 → 统计聚合 → 策略调优闭环 |
| **运营闭环** | 可持久化待办、采购状态流转、分批收货、人工回填与核验状态 |
| **可信执行** | 工具网关、幂等执行记录、审批/执行分离、采购草稿回读、未知写入待核验 |
| **任务可靠性** | SQLite 持久队列、租约/心跳、检查点、事件游标、取消与调用预算 |
| **工作台** | 待我处理、任务搜索分页、独立详情、产物、会话恢复与库存联动 |

### 技术栈

| 层级 | 技术 | 说明 |
| :--- | :--- | :--- |
| **后端框架** | FastAPI 0.115 (Python 3.11+) | RESTful API + SSE + Swagger/Scalar 文档 |
| **前端框架** | React 19 + TypeScript 6 + Vite 8 | SPA 单页应用 + React Router 7，TypeScript 严格模式 |
| **前端样式** | Tailwind CSS 4 + Framer Motion 12 | 响应式仪表盘设计 |
| **状态管理** | Zustand 5 | 轻量级全局状态管理 |
| **图表库** | Recharts 3 | 折线图/柱状图/饼图/面积图 |
| **可视化** | EntityGraph(SVG) | 实体关系图浏览器 |
| **Markdown** | react-markdown + remark-gfm | AI 回复 Markdown 渲染(表格/代码块/列表) |
| **AI 引擎** | LangChain + 自建 Agent Runtime/RunWorker | 统一 Tool Calling 与持久执行；LangGraph 仍为依赖，未接入 checkpointer |
| **LLM** | OpenAI 兼容(Qwen 3.5 / GPT-4 等) | 通过独立 ThreadPoolExecutor 调度 |
| **可观测性** | prometheus_client + OpenTelemetry | 14+ 指标、Histograms、OTel trace 接入点 |
| **关系数据库** | SQLite(WAL 模式) | 线程安全,支持并发读写 |
| **向量数据库** | SQLite + sqlite-vec | 向量嵌入 + vec0 虚拟表索引 + 自动修复 |
| **嵌入模型** | text2vec-base-chinese(ModelScope) | 中文文本向量化,本地缓存优先 |
| **因果推断** | scikit-learn + statsmodels + networkx | DID/PSM/增量性测试/马尔可夫链 |

### 已实施优化总览（历史能力与本次增量）

| 优化代号 | 名称 | 层级 | 关键收益 |
| :--- | :--- | :--- | :--- |
| **N1** | Continuous Learning 闭环 | 后端 | 反馈驱动策略调优,自我进化能力 |
| **N2** | Palantir Ontology | 后端 | 实体关系建模与推理,知识图谱化 |
| **P2** | LLM 专用线程池 | 后端 | 隔离 LLM 阻塞影响,可监控利用率 |
| **A2** | Supervisor Replan | 后端 | 任务失败自动重规划,容错能力跃升 |
| **P3** | Prometheus + OTel | 后端 | 全栈可观测,14+ 指标 + 直方图分位数 |
| **Q1** | BaseMemoryStore 重构 | 后端 | 统一连接管理,`db_conn()` 上下文管理器 |
| **Q2** | 分层异常处理 | 后端 | 30+ 处 broad `except Exception` 重构,具体异常优先 |
| **F1-F16** | 前端 16 项深度优化 | 前端 | API 补全、类型清理、性能优化、新页面、Replan 可视化 |
| **runtime-v1** | Agent Harness 与补货闭环 | 后端 | 统一运行时、持久任务、审批恢复、草稿回读与固定契约验收 |
| **2026-10 工作台** | 任务与交互优化 | 前后端 | 汇总待办、历史分页、独立详情、取消重试、会话恢复与明确数据状态 |

### 项目结构

```
crossborder/
├── backend/                              # Python 后端
│   ├── main.py                           # FastAPI 入口(生命周期 + 路由注册)
│   ├── websocket.py                      # WebSocket 实时推送
│   ├── requirements.txt
│   │
│   ├── agents/                           # 专业 Agent 定义，共用 Agent Runtime
│   │   ├── __init__.py                   # AgentRegistry
│   │   ├── base.py                       # BaseAgent + 分层异常处理(Q2)
│   │   ├── analytics_agent.py            # 分析 Agent
│   │   ├── content_agent.py              # 内容生成
│   │   ├── customer_service_agent.py     # 智能客服
│   │   ├── general_agent.py              # 通用兜底
│   │   ├── marketing_agent.py            # 营销
│   │   └── supply_chain_agent.py         # 供应链
│   │
│   ├── api/                              # 50+ API 路由文件
│   │   ├── runs.py                       # 任务、待办、时间线、事件与产物
│   │   ├── stream.py                     # SSE 兼容传输入口
│   │   ├── memory.py                     # F15: 8 端点(四层记忆浏览 + 整合)
│   │   ├── observability.py              # P3+F16: 5 端点(Prometheus + LLM Pool)
│   │   ├── ontology.py                   # N2: 7 端点(实体关系图)
│   │   ├── agents.py                     # N1: Agent 反馈 + 统计 + 聚合
│   │   ├── collaboration.py              # A2: 协作 + Replan
│   │   ├── knowledge_base.py             # RAG 知识库(Q1 重构)
│   │   ├── rules.py                      # 领域规则 & 合规
│   │   ├── scheduler_api.py              # 定时任务(9 端点)
│   │   └── ...                           # 40+ 业务 API
│   │
│   ├── services/                         # 业务服务层
│   │   ├── agent_runtime.py              # 模型循环、工具网关与预算
│   │   ├── run_store.py                  # 持久队列、租约、事件与产物
│   │   ├── run_worker.py                 # 后台执行、心跳与恢复
│   │   ├── replenishment.py              # 补货提案、草稿保存与回读
│   │   ├── attention_inbox.py            # 跨来源待办汇总
│   │   ├── orchestrator.py               # 编排器(记忆注入 + Self-Reflection)
│   │   ├── intent_classifier.py          # 意图分类(TF-IDF + LLM)
│   │   ├── tools.py                      # 38 个 LangChain 工具
│   │   ├── knowledge_base.py             # RAG(混合检索 + CRAG + vec0 自修复)
│   │   ├── memory.py                     # 四层记忆 + 整合器 + Handoff
│   │   ├── memory_base.py                # Q1: BaseMemoryStore(`db_conn()`)
│   │   ├── ontology.py                   # N2: Palantir Ontology 服务
│   │   ├── continuous_learning.py        # N1: 反馈驱动学习
│   │   ├── workflow_engine.py            # 声明式工作流(Checkpoint/Resume)
│   │   ├── guardrails.py                 # 安全护栏 + SafetyValves
│   │   ├── scheduler.py                  # 定时调度
│   │   ├── multi_agent/
│   │   │   └── collaboration.py          # A2: Supervisor + Plan-Execute-Replan
│   │   └── ...                           # 其他服务
│   │
│   ├── evals/                            # 固定 Harness 验收集
│   ├── tests/                            # 隔离数据库回归
│   ├── skills/                           # 15 个 Skill 模块
│   │   ├── skill_loader.py               # 三层渐进式加载
│   │   └── ...
│   │
│   ├── utils/
│   │   ├── llm_executor.py               # P2: LLM 专用 ThreadPoolExecutor
│   │   ├── llm_client.py                 # LLM 客户端(限流/重试/缓存)
│   │   ├── llm_cache.py                  # 语义缓存
│   │   └── ...
│   │
│   └── models/
│       ├── database.py                   # 关系库 + 向量库(Q1 重构)
│       └── schemas.py                    # Pydantic 模型
│
├── frontend/                             # React 前端
│   ├── src/
│   │   ├── pages/                        # 业务工作台与二级页面
│   │   │   ├── InboxPage.tsx             # 待我处理
│   │   │   ├── RunDetailPage.tsx         # 独立任务详情
│   │   │   ├── ChatPage.tsx              # AI 助手、持久事件与会话恢复
│   │   │   ├── MemoryPage.tsx            # F15: 7 统计 + 4 Tab 记忆浏览器
│   │   │   ├── ObservabilityPage.tsx     # F16: Prometheus + LLM Pool
│   │   │   ├── OntologyPage.tsx          # F6: 实体关系图浏览
│   │   │   ├── CollaborationPage.tsx     # F4: Replan 时间线 + 黑板快照
│   │   │   ├── CommentInsightPage.tsx    # 5 维情感分析
│   │   │   ├── AuditPage.tsx             # F10: 审计日志
│   │   │   ├── TenantPage.tsx            # F11: 多租户管理
│   │   │   ├── FeedbackInsightPage.tsx   # F8: Continuous Learning UI
│   │   │   └── ...                       # 其他业务页面
│   │   ├── components/
│   │   │   ├── EntityGraph.tsx           # F6: SVG 关系图
│   │   │   ├── FeedbackButtons.tsx       # F3: 反馈按钮
│   │   │   ├── Skeleton.tsx              # 骨架屏
│   │   │   ├── charts/                   # 4 个图表组件(memo 化)
│   │   │   └── layout/                   # Header/Sidebar(memo 化)
│   │   ├── services/
│   │   │   ├── api.ts                    # 6 大 API 域(40+ 接口)
│   │   │   ├── runs.ts                   # 任务 API、幂等创建与游标补读
│   │   │   ├── chatRequest.ts            # 单次请求与取消生命周期
│   │   │   ├── stream.ts                 # 兼容 SSE 客户端
│   │   │   └── websocket.ts              # WebSocket 客户端
│   │   ├── store/                        # Zustand 状态
│   │   ├── types/                        # 786 行,零 any
│   │   └── locales/                      # i18n
│   └── package.json
│
├── docs/                                 # 项目文档
│   ├── DESIGN.md                         # 本文件
│   ├── AGENT_HARNESS_IMPLEMENTATION.md
│   └── FRONTEND_WORKSPACE_OPTIMIZATION.md
└── README.md                             # 项目说明
```

---

## 二、核心推理链路

### 2.0 业务记录与执行记录的关系

Agent 的文本回复、草稿、审批和业务执行是不同状态，不能以自然语言“已处理”替代真实业务结果。

```
页面业务上下文 / 用户输入
  → AgentWork 创建（会话、用户、上下文、输入）
  → 分析或生成草稿
  → 审批 / 人工处理 / 平台执行
  → 待核验或已核验
  → 结果、责任人和人工凭证持久化
```

`agent_work` 保存任务输入、页面上下文、结构化结果、负责人、操作者、人工处理凭证和状态。平台读取遵守能力矩阵：未连接、权限未验证或接口未接入时返回结构化不可用状态，不返回样例数据，也不将其记为客户端异常。

#### 运营待办与采购收货

`operational_tasks` 以“异常类别 + 业务对象 + 规则”作为活动任务去重键。扫描持续发现同一异常时刷新证据；未领取任务在下一次扫描确认恢复后自动关闭。采购单生命周期为 `draft → submitted → confirmed → in_transit → partially_received → received`，也可在允许的阶段取消。收货数量不能超过采购数量，且只增加采购单指定仓库的库存。

### 2.1 持久任务端到端流程

```text
ChatPage / 任务表单 / 低库存扫描
  → 任务 API / 内部 RunStore 创建（输入、会话、模式、上下文、幂等键）
  → RunStore 保存 queued 任务 → 返回 202 与任务 ID
  → RunWorker 领取租约并定期心跳
      ├─ chat：指代消解 → 意图分类 → 记忆注入 → Skill/Agent/Supervisor
      │          → AgentRuntime + ToolGateway → 保存分析结果与产物
      └─ replenishment：库存/销量/在途 → 提案 → waiting_approval
                           → 批准后重新入队 → 重验数据 → 保存草稿 → 回读
  → RunStore 保存状态、事件、用量和回执
  → 前端订阅 SSE / 查询详情与时间线 → 反馈或人工核验
```

任务执行独立于 HTTP/SSE 连接。`api/stream.py` 仅创建同类 Run 并订阅事件，响应头提供 `X-Agent-Run-Id`；旧 JSON 聊天和快捷工作流接口等待同类任务结果。声明式工作流仍由 `WorkflowEngine` 执行，复用补货提案、幂等账本与回读逻辑。

`agent_runs` 负责执行生命周期，`agent_work` 保留业务分析、责任人和人工凭证；它们通过 `work_id` / `run_id` 关联，职责不互相替代。

### 2.2 状态、租约与恢复

| 状态 | 含义与转换 |
| :--- | :--- |
| `queued` | 待领取；创建任务和批准补货提案后进入 |
| `running` | worker 持有有效租约，持续更新心跳 |
| `waiting_approval` | 提案已保存；批准回到 queued，拒绝进入 cancelled |
| `completed` | 本次任务交付完成；聊天分析完成不等于建议已执行，补货完成只表示本地草稿已保存并核验 |
| `failed` | 分析或执行失败，保留错误与已保存结果 |
| `cancelled` | 已取消或提案被拒绝；运行中取消先设置请求标志，再等待执行端确定终态 |
| `verification_required` | 写入结果不确定，保留部分回执，等待业务核验 |

RunStore 用 SQLite 事务领取队列，租约默认 120 秒，worker 每 20 秒心跳。检查点、事件、产物和完成状态写入均验证有效租约，旧 worker 不能发布完成结果。

租约过期后可领取中断任务。若检查点已标记写入开始，则进入 `verification_required`，不重放未知写入。聊天已保存的完整分析结果可复用；保存前中断可能重新执行只读分析，当前不支持每个模型轮次的消息历史恢复。

### 2.3 持久事件与交付协议

SSE 使用 `id: <seq>`，JSON 数据包含 `type`、`seq`、`created_at` 和对应字段。客户端通过 `after` 或 `Last-Event-ID` 补读并按序号去重；聊天结果发布键持久化，避免重启后重复交付同类事件。连接关闭只结束订阅，不取消任务。

| 事件 | 主要字段 | 用途 |
| :--- | :--- | :--- |
| `run` | `run_id`、`status` | 初始任务状态 |
| `progress` | `content`，可含 `recovered` | 执行、恢复、审批与取消进度 |
| `work` | `work.id`、`work.status` | 关联业务工作记录 |
| `intent` / `routing` | 意图、置信度或路由信息 | 实际识别和分发记录 |
| `tools_used` | `tools`、`round` | 工具调用与证据 |
| `content` | `content` | 已生成回复；当前 worker 保存完整分析后发布，不承诺逐 token 输出 |
| `actions` / `data_card` | `actions` / `data` | 待执行建议或结构化业务数据 |
| `suggestions` | `suggestions` | 后续建议 |
| `waiting_approval` / `cancelled` | 任务状态 | 等待审批或取消终态 |
| `done` / `error` | `run_id`、`status`、`full_text`、`content` | 完成交付或失败/待核验 |

事件流在终态或等待审批且事件已读完时关闭；审批后需重新订阅。时间线接口提供 JSON 游标分页，供独立详情查看历史，无需维持 SSE 连接。界面呈现工具与业务进度，不展示模型内部推理。

### 2.4 模型循环与工具网关

`AgentRuntime` 保留发起工具调用的 assistant 消息，以及每个对应的 ToolMessage，统一服务 Skill、Agent 和 Supervisor。模型调用调度到 LLM 专用线程池并设置超时；与业务上下文相关的决策关闭旧查询文本缓存。

`ToolGateway` 在可见 schema 和实际调用两处检查工具集合，校验 JSON 参数、函数签名、副作用与超时。未声明工具的 Skill 不继承全部业务工具；写工具返回未执行提案或人工处理状态。上下文限制页面字段与记忆长度，参考资料按需加载并限制路径越界。

工具结果超过长度阈值时保存完整产物，模型只接收带 `truncated` 和产物编号的预览。达到工具轮次上限后只能基于已有证据总结；最终总结不能继续发起操作。缺少有效模型或可交付内容时任务失败，不使用演示回复冒充结果。

### 2.5 预算、模型档位与记录

默认任务预算为 16 次模型调用、40 次工具调用、100,000 token 预留，每次领取最多执行 300 秒。分类、指代消解、Supervisor 和工具循环共同消耗预算；模型/工具次数与 token 预留在检查点累计，恢复时不会清零。

`context.model_profile` 支持 `fast`、`standard`、`deep`；对应 `LLM_MODEL_FAST`、`LLM_MODEL`、`LLM_MODEL_DEEP`，可选档位为空时继承标准模型。记录模型标识、输入与工具 schema 哈希、Skill 版本和正文哈希。

token 采用消息和工具 schema 长度加输出预留估算，界面用量不是供应商账单。当前尚无按货币金额限额、真实费用统计或模型效果对比。

### 2.6 补货提案与审批执行

提案读取商品、指定仓库库存、近 30 天销量和未完成在途采购。缺少销量时使用注明依据的安全库存规则；多仓销量无法归属时不生成仓库销量预测，库存缺少店铺字段时拒绝按店铺补货。

审批仅使任务重新入队。执行前校验库存、安全水位、在途采购、成本和提案时效；证据变化要求重新分析。采购草稿通过 ActionStore 幂等保存，再回读商品、数量、仓库及 draft 状态；核验失败进入 `verification_required`。缺少币种时不合计采购金额。

低库存扫描为同一未解决运营待办关联一个补货 Run，只准备提案并等待人工审批。采购草稿不代表供应商订单；库存版本校验与草稿写入尚未封装为同一事务。

### 2.7 任务与工作台 API

| 方法 | 路径 | 契约 |
| :--- | :--- | :--- |
| POST | `/api/runs` | 创建，返回 202；`mode` 为 chat 或 replenishment；相同幂等键/输入复用任务，不同输入返回 409 |
| GET | `/api/runs` | `limit`（1–200）、`offset`、`status`、`search`、`session_id`；返回 data 与 total |
| GET | `/api/runs/inbox` | 跨来源待办，返回 data、total、errors、truncated |
| GET | `/api/runs/{id}` | 按编号获取详情，不依赖列表范围 |
| POST | `/api/runs/{id}/approve` | 批准或拒绝 waiting_approval 提案；非法状态返回 409 |
| POST | `/api/runs/{id}/cancel` | 请求取消；运行中可能仍返回 running，不能当作已取消 |
| GET | `/api/runs/{id}/events` | SSE；非负 after 游标及 Last-Event-ID |
| GET | `/api/runs/{id}/timeline` | JSON 历史分页；after、limit、has_more、next_cursor |
| GET | `/api/runs/{id}/artifacts` | 产物清单 |
| GET | `/api/runs/{id}/artifacts/{artifact_id}` | 指定任务产物内容 |
| GET | `/api/workflows/executions/{execution_id}` | 指定工作流详情，旧终态记录按编号加载 |
| GET | `/api/supply-chain/purchase-orders/{order_id}` | 采购回执对应的业务记录 |

任务、事件、时间线及产物读取先验证 owner；身份来自可信中间件 `request.state.user_id`，未提供中间件时使用 `AGENT_LOCAL_OWNER` 或 `local_user`，不能由请求体指定。历史审批和工作流未增加 owner，仅向本地工作区身份汇总；这不构成既有业务表的多租户隔离。

待办汇总每类新任务状态和待审批列表最多取 200 条；超过范围会标记 truncated 并链接可分页源页面，某来源失败时返回 errors，界面提示统计不完整。

---

## 三、LLM 客户端与线程池架构

### 3.1 客户端能力矩阵

| 能力 | 实现 | 说明 |
| :--- | :--- | :--- |
| **令牌桶限流** | `TokenBucket(rate=2.0, capacity=10)` | 防止 API 过载 |
| **指数退避重试** | 最多 3 次,区分 429 和 timeout | 提高可靠性 |
| **语义缓存** | 相似度 ≥ 0.95 命中,TTL 1 小时 | 降低成本和延迟 |
| **工具绑定感知** | 绑定工具时禁用缓存 | 避免缓存工具调用结果 |
| **优雅降级** | 重试耗尽返回中文降级响应 | 保证用户体验 |
| **Mock 模式** | API Key 未配置时使用 MockLLM | 开发环境友好 |

### 3.2 P2: LLM 专用线程池

LLM 调用是阻塞的同步操作,直接放在 asyncio 事件循环中会阻塞其他请求。**P2 优化**引入了独立的 `ThreadPoolExecutor`:

```python
# utils/llm_executor.py
_llm_executor: ThreadPoolExecutor | None = None
_max_workers: int = 8

def get_llm_executor() -> ThreadPoolExecutor:
    """懒初始化单例线程池,避免每次调用都创建"""
    global _llm_executor
    if _llm_executor is None:
        _llm_executor = ThreadPoolExecutor(
            max_workers=_max_workers,
            thread_name_prefix="llm-worker"
        )
    return _llm_executor

async def run_llm(func, *args, **kwargs):
    """将同步 LLM 调用调度到专用线程池"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(get_llm_executor(), func, *args, **kwargs)
```

**关键收益**:
- 隔离 LLM 阻塞对主事件循环的影响
- 显式控制并发数(防止过载)
- **F16**: `/api/observability/llm-pool` 端点暴露利用率,前端 `ObservabilityPage` 实时展示

### 3.3 缓存安全

缓存写入时检查 `result.content` 非空,避免缓存空回复(Qwen 思考模式可能导致 content 为空):

```python
if query and isinstance(result, AIMessage) and result.content:
    llm_cache.store(query, result.content, intent="", model_name=self._model_name)
```

---

## 四、意图分类与路由

### 4.1 混合意图分类器

采用 TF-IDF 规则 + LLM 混合分类策略,兼顾速度和准确性:

```
用户输入
  │
  ▼
┌──────────────────────────┐
│ 1. TF-IDF 规则分类        │
│    _tfidf_classify()      │
│    • 关键词加权匹配        │
│    • sigmoid 校准置信度    │
│    • 速度: <10ms           │
└────────────┬─────────────┘
             │
      置信度 ≥ 0.7?
        │         │
       是         否
        │         │
        ▼         ▼
   直接返回   ┌──────────────────────────┐
   规则结果   │ 2. LLM 分类               │
             │    • 注入 context_summary  │
             │    • 结构化 JSON 输出       │
             │    • 速度: 1-3s             │
             └────────────┬─────────────┘
                          │
                ┌─────────┴──────────┐
                │ 3. 冲突仲裁          │
                │    规则与LLM不一致时: │
                │    规则权重 0.4       │
                │    LLM权重 0.6       │
                └─────────┬──────────┘
                          │
                          ▼
                    最终意图 + 置信度
```

### 4.2 意图类别(15 类)

| 意图 | 说明 |
| :--- | :--- |
| `comment_analysis` | 评论分析与情感识别 |
| `ad_optimization` | 广告优化建议 |
| `product_analysis` | 产品选品分析 |
| `supply_chain` | 供应链管理 |
| `content_creation` | 内容创作 |
| `dashboard` | 数据概览查询 |
| `attribution` | 归因分析与渠道贡献 |
| `general` | 通用对话(兜底) |
| `competitor_monitoring` | 竞品监控 |
| `pricing_strategy` | 定价策略 |
| `compliance_check` | 合规检查 |
| `order_management` | 订单管理 |
| `customer_intelligence` | 客户智能 |
| `after_sales` | 售后自动化 |
| `seo_optimization` | SEO 优化 |

### 4.3 三级路由策略

```
意图分类结果
  │
  ▼
┌──────────────────────────┐
│ 1. Skill 匹配             │
│    skill_loader.find_by_  │
│    intent(intent)          │
│    14 条语义映射           │
└────────────┬─────────────┘
             │
         匹配到 Skill?
        │           │
       是           否
        │           │
        ▼           ▼
  Skill 执行   ┌──────────────────────────┐
               │ 2. Agent 匹配             │
               │    置信度 ≥ 0.85?          │
               │    且 Agent 非 general?    │
               └────────────┬─────────────┘
                            │
                       匹配到 Agent?
                      │           │
                     是           否
                      │           │
                      ▼           ▼
                Agent 执行   ┌──────────────────────────┐
                             │ 3. LLM + Tool Calling     │
                             │    通用工具调用模式         │
                             │    统一 Runtime 与工具网关  │
                             │    受轮次与累计调用预算约束  │
                             └──────────────────────────┘
```

### 4.4 路由矩阵

| 意图 | 路由目标 | 说明 |
| :--- | :--- | :--- |
| `content_creation` | `content-creation` Skill | 完全 Skill 处理 |
| `comment_analysis` | `comment-reply` Skill | 混合:数据查询 Python + 回复 Skill |
| `ad_optimization` | `ad-advisor` Skill | 混合:数据查询 Python + 建议 Skill |
| `product_analysis` | `product-advisor` Skill | 混合:数据查询 Python + 建议 Skill |
| `dashboard` | `dashboard-interpret` Skill | 混合:数据聚合 Python + 解读 Skill |
| `general` | `chat-agent` Skill | 完全 Skill 处理 |
| `supply_chain` | SupplyChainAgent | 读取供应链数据；采购草稿经补货提案、审批与回读链路 |
| `attribution` | AttributionAgent | 保留 Python(复杂归因模型计算) |
| `competitor_monitoring` | `competitor-monitor` Skill | Skill 独立处理 |
| `pricing_strategy` | `pricing-advisor` Skill | Skill 独立处理 |
| `compliance_check` | `compliance-checker` Skill | Skill 独立处理 |
| `order_management` | `order-manager` Skill | Skill 独立处理 |
| `customer_intelligence` | `customer-intelligence` Skill | Skill 独立处理 |
| `after_sales` | `after-sales` Skill | Skill 独立处理 |
| `seo_optimization` | `seo-advisor` Skill | Skill 独立处理 |

---

## 五、Agent 架构

### 5.1 Agent 基类设计

```
BaseAgent (抽象基类)
├── name: str                 # Agent 唯一标识
├── description: str          # Agent 功能描述
├── supported_intents: list   # 支持的意图类别
├── soul: str                # 系统提示与 Agent 身份
├── skill_names / tool_names # 声明可用能力
├── execute()                # 专业业务执行入口
├── execute_with_tools()     # AgentRuntime + ToolGateway，共用调用预算
└── get_suggestions()        # 获取建议提示词

AgentRegistry
└── register(cls, agent_cls)  # 装饰器注册
└── get_all() / get(name)     # 查询已注册 Agent
```

### 5.2 已注册 Agent(7 个)

| Agent 类 | 名称 | 功能 | 支持意图 |
| :--- | :--- | :--- | :--- |
| `CustomerServiceAgent` | customer_service | 智能客服 | comment_analysis, general |
| `AnalyticsAgent` | analytics | 归因 + 仪表盘 | attribution, dashboard |
| `MarketingAgent` | marketing | 评论/广告/内容 | comment_analysis, ad_optimization, content_creation |
| `SupplyChainAgent` | supply_chain | 库存管理/补货 | supply_chain |
| `ContentAgent` | content | Listing 标题/脚本/Hook | content_creation |
| `GeneralAgent` | general | 通用兜底 | general |
| `HookGeneratorAgent` | hook_generator | 短视频 Hook | content_creation |

### 5.3 编排器增强能力

`UnifiedAgentRouter` 在基础路由之上,提供以下增强:

| 能力 | 实现 | 说明 |
| :--- | :--- | :--- |
| **指代消解** | `CoreferenceResolver` | 解析"它""这个"等代词 |
| **查询重写** | `QueryRewriter` | 检测查询类型、扩展查询词 |
| **记忆增强 Prompt** | `_build_memory_enhanced_prompt()` | 注入用户画像、历史对话、推荐工具 |
| **执行约束** | `AgentRuntime` + `ToolGateway` | 保留工具消息协议，校验权限、参数、副作用与预算 |
| **LLM 增强** | 响应过短时二次增强 | Agent 返回内容不足时用 LLM 扩展 |

---

## 六、Supervisor 多 Agent 协作与 Replan(A2)

### 6.1 协作模式

A2 优化引入了**Plan-and-Execute + Replan** 模式,Supervisor 将复杂用户请求分解为可执行的子任务,并在子任务失败时自动重规划:

```
用户输入
  │
  ▼
┌──────────────────────────────────────────┐
│ 1. 任务分解 (DECOMPOSE)                    │
│    SupervisorAgent._decompose()           │
│    输出: list[SubTask]                    │
│    每个 SubTask 含:                       │
│    • id / description / agent            │
│    • depends_on (依赖图)                  │
│    • expected_outcome (期望产出)           │
└────────────────┬─────────────────────────┘
                 │
                 ▼
┌──────────────────────────────────────────┐
│ 2. 分解验证 (VERIFY)                       │
│    SupervisorAgent._verify_decomposition()│
│    LLM 自检分解合理性                       │
└────────────────┬─────────────────────────┘
                 │
                 ▼
┌──────────────────────────────────────────┐
│ 3. 执行 (EXECUTE)                          │
│    按 depends_on 拓扑序执行                │
│    每批并行运行无依赖的子任务                │
└────────────────┬─────────────────────────┘
                 │
                 ▼
┌──────────────────────────────────────────┐
│ 4. 失败检测 + Replan                       │
│    任何子任务失败 → 触发 Replan            │
│    replan_history.append({                │
│      "trigger_batch": idx,                │
│      "reason": "...",                     │
│      "failed_tasks": [...],               │
│      "unexpected_tasks": [...],           │
│      "replan_attempt": N                  │
│    })                                     │
│    LLM 基于失败原因生成新的子任务列表        │
└────────────────┬─────────────────────────┘
                 │
                 ▼
┌──────────────────────────────────────────┐
│ 5. 结果聚合 (AGGREGATE)                    │
│    SupervisorAgent._aggregate()           │
│    整合所有子任务结果 + 黑板快照            │
│    输出最终统一回复                         │
└──────────────────────────────────────────┘
```

### 6.2 SubTask 数据结构(A2 新增字段)

```python
@dataclass
class SubTask:
    id: str                          # 子任务 ID,如 "st_1"
    description: str                 # 自然语言描述
    agent: str                       # 分配的 Agent 名称
    depends_on: list[str]            # 依赖的前置子任务 ID
    expected_outcome: str = ""       # A2: 期望产出,用于验证成功
    status: str = "pending"          # pending / running / success / failed
    result: Any = None
    error: str | None = None
```

### 6.3 CollaborationResult

```python
@dataclass
class CollaborationResult:
    summary: str                                # 协作总结
    subtask_results: list[SubTaskResult]        # 各子任务结果
    blackboard_snapshot: dict                   # 协作黑板快照
    duration_ms: float                          # 总耗时
    replan_history: list[dict]                  # A2: 每次 Replan 的原因与动作
```

### 6.4 前端可视化(F4)

`CollaborationPage` 展示:
- 每个子任务的状态徽章
- 期望产出 vs 实际产出的对比
- **Replan 时间线**(展开折叠面板)显示每次重规划的原因、失败任务、新生成的任务
- 黑板快照(JSON 可折叠)

---

## 七、Skills 架构

### 7.1 设计规范

遵循 Anthropic 开放 Skill 规范(ADR-034),实现 Prompt 与代码解耦:

```
skill-name/
├── SKILL.md          # 必需:YAML 元数据 + Markdown 指令
├── scripts/          # 可选:可执行脚本
├── references/       # 可选:按需加载的参考文档
└── assets/           # 可选:模板、资源文件
```

### 7.2 三层渐进式加载

| 层级 | 加载内容 | 加载时机 | Token 消耗 |
| :--- | :--- | :--- | :--- |
| **L1 目录层** | `name` + `description` | 启动时全量加载 | ~50-100 tokens/skill |
| **L2 指令层** | 完整 SKILL.md body | 路由匹配时按需加载 | ~5000 tokens |
| **L3 资源层** | `references/` 目录文件 | body 引用时按需加载 | 按需 |

**关键价值**:即使安装了 15 个 Skill,初始加载也仅 750-1500 tokens。相比将所有指令写入单体式系统提示词,上下文使用量显著减少。

### 7.3 Skill 清单(15 个)

| # | Skill | 设计模式 | 对应 Agent | 集成方式 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `content-creation` | Generator + Inversion | ContentAgent | 完全委托 |
| 2 | `hook-generator` | Generator | HookGeneratorAgent | 路由就绪 |
| 3 | `comment-reply` | Reviewer + Pipeline | MarketingAgent | 部分委托 |
| 4 | `chat-agent` | Tool Wrapper | GeneralAgent | 完全委托 |
| 5 | `ad-advisor` | Advisor + Analyzer | MarketingAgent | 混合模式 |
| 6 | `dashboard-interpret` | Advisor + Analyst | AnalyticsAgent | 混合模式 |
| 7 | `product-advisor` | Advisor + Analyst | AnalyticsAgent | 混合模式 |
| 8 | `competitor-monitor` | Monitor + Analyzer | - | Skill 独立(3 工具) |
| 9 | `pricing-advisor` | Advisor + Calculator | - | Skill 独立(3 工具) |
| 10 | `compliance-checker` | Checker + Reporter | - | Skill 独立(3 工具) |
| 11 | `order-manager` | Tracker + Handler | - | Skill 独立(3 工具) |
| 12 | `comment-insight` | Analyst + Reporter | - | Skill 独立(4 工具) |
| 13 | `customer-intelligence` | Analyst + Strategist | - | Skill 独立(4 工具) |
| 14 | `after-sales` | Classifier + Resolver | - | Skill 独立(5 工具) |
| 15 | `seo-advisor` | Researcher + Optimizer | - | Skill 独立(3 工具) |

### 7.4 Skill 设计模式

| 模式 | 适用场景 | 示例 Skill |
| :--- | :--- | :--- |
| **流水线** | 步骤固定、顺序明确 | comment-reply |
| **分支** | 多种输入类型/场景 | compliance-checker |
| **工具选择** | 同一任务多工具可选 | ad-advisor |
| **验证-修复** | 对质量要求高 | content-creation |
| **模板填充** | 输出格式固定 | comment-insight |

---

## 八、四层记忆系统 + 整合器 + Handoff

### 8.1 四层记忆架构

```
┌─────────────────────────────────────────────────────────────┐
│                    MemoryManager (统一入口)                    │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │ Working      │  │ Episodic     │  │ Semantic         │  │
│  │ Memory       │  │ Memory       │  │ Memory           │  │
│  │              │  │              │  │                   │  │
│  │ 增量摘要     │  │ 对话历史     │  │ 用户画像          │  │
│  │ >30条触发    │  │ 语义搜索     │  │ 实体记忆          │  │
│  │ 保留最近20条 │  │ vec0索引     │  │ 偏好演化          │  │
│  │              │  │ 时间衰减     │  │ 行为模式追踪      │  │
│  └──────────────┘  └──────────────┘  └──────────────────┘  │
│                                                              │
│  ┌──────────────┐  ┌──────────────────┐  ┌──────────────┐  │
│  │ Procedural   │  │ Consolidator     │  │ Session      │  │
│  │ Memory       │  │                  │  │ Handoff      │  │
│  │              │  │ 记忆整合器       │  │              │  │
│  │ 执行策略     │  │ • Episodic 合并  │  │ 跨会话交接   │  │
│  │ 成功率追踪   │  │ • Procedural 去冗│  │ 关键决策传递 │  │
│  │              │  │ • 90 天过期清理  │  │ 待办任务传递 │  │
│  └──────────────┘  └──────────────────┘  └──────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 8.2 各层详细设计

#### Working Memory
- **增量摘要机制**:超过 30 条消息触发摘要压缩,保留最近 20 条原始消息
- **摘要由 LLM 生成**:将历史消息压缩为关键要点
- **存储**:内存中,会话级别

#### Episodic Memory
- **双表存储**:`episodic_memory`(元数据)+ `episodic_memory_vec`(向量索引)
- **语义搜索**:优先 vec0 索引搜索,回退暴力搜索,再回退时间排序
- **时间衰减**:`time_decay = 0.5 ** (days_ago / 30)`,半衰期 30 天
- **存储**:SQLite + vec0 虚拟表

#### Semantic Memory
- **用户画像**:20+ 字段(`preferred_platforms`, `categories`, `budget_range`, `language`, `behavior_patterns`, `frequent_intents`, `avg_session_length` 等)
- **实体记忆**:产品/竞品/供应商等实体知识
- **偏好演化**:记录用户偏好随时间的变化轨迹
- **行为模式追踪**:按星期+小时维度记录意图模式

#### Procedural Memory
- **执行策略记录**:Agent 在不同意图下采用的策略
- **成功率追踪**:记录每种策略的成功率
- **去冗余**:合并相同意图下的重复策略

### 8.3 Q1: BaseMemoryStore 重构

`Q1 优化`将所有 Memory 子类继承自统一的 `BaseMemoryStore`,提供 `db_conn()` 上下文管理器:

```python
# services/memory_base.py
class BaseMemoryStore:
    def db_conn(self):
        """统一连接管理,自动关闭、异常回滚"""
        conn = self._get_conn()
        try:
            yield conn
        finally:
            conn.close()
```

**关键收益**:
- 统一连接生命周期,杜绝泄漏
- 异常自动回滚
- 标准化所有记忆子类的数据库操作

### 8.4 记忆整合器

`MemoryConsolidator` 定期执行:

1. **Episodic 合并**:合并 30 天以上的旧 Episodic 记忆为摘要
2. **Procedural 去冗余**:合并相同意图下的重复策略
3. **过期清理**:90 天以上的记忆自动清理
4. **Session Handoff 触发**:在会话结束时保存关键决策与待办

### 8.5 Session Handoff

跨会话交接:在用户结束当前会话时,自动保存:
- 关键决策(用户已批准的操作)
- 待办任务(尚未完成的事项)
- 上下文状态(下次会话需要的关键信息)

下次会话开始时,Supervisor 自动加载 handoff 内容,实现无缝续接。

### 8.6 记忆增强 Prompt

`_build_memory_enhanced_prompt()` 将记忆注入 LLM 上下文:

```
系统提示词结构:
┌─────────────────────────────────────┐
│ 1. 角色定义                          │
│    "你是 CrossBorder AI 助手"        │
├─────────────────────────────────────┤
│ 2. 用户画像(Semantic Memory)        │
│    偏好平台/品类/预算/语言            │
├─────────────────────────────────────┤
│ 3. 历史对话摘要(Episodic Memory)    │
│    最近相关对话的关键要点             │
├─────────────────────────────────────┤
│ 4. 推荐工具组合(Procedural Memory)  │
│    该意图下成功率最高的工具组合       │
├─────────────────────────────────────┤
│ 5. Session Handoff(若有)             │
│    上次会话的关键决策与待办           │
├─────────────────────────────────────┤
│ 6. CoT 推理指令                      │
│    <thought> 先思考再行动 </thought>  │
└─────────────────────────────────────┘
```

### 8.7 F15: 记忆浏览器 API

`backend/api/memory.py` 暴露 8 个端点供前端 MemoryPage 浏览:

| 端点 | 方法 | 功能 |
| :--- | :--- | :--- |
| `/api/memory/stats` | GET | 7 项统计指标 |
| `/api/memory/profiles` | GET | 用户画像列表 |
| `/api/memory/profiles/{user_id}` | GET | 单个用户画像详情 |
| `/api/memory/episodes` | GET | 情景记忆列表 |
| `/api/memory/entities` | GET | 实体记忆列表 |
| `/api/memory/procedural` | GET | 程序性记忆列表 |
| `/api/memory/handoffs` | GET | 跨会话交接列表 |
| `/api/memory/consolidate` | POST | 触发记忆整合 |

**前端 MemoryPage(F15)**:7 统计卡片 + 4 Tab 切换(Profile/Episode/Entity/Procedural/Handoff)+ 触发整合按钮。

---

## 九、RAG 知识库

### 9.1 混合检索架构

```
用户查询
  │
  ▼
┌──────────────────────────┐
│ 查询重写                  │
│ QueryRewriter             │
│ • 检测查询类型             │
│ • 获取搜索策略             │
│ • 扩展查询词               │
└────────────┬─────────────┘
             │
             ▼
┌──────────────────────────┐
│ 并行双路检索              │
│                           │
│ ┌─────────┐ ┌──────────┐ │
│ │ Vector  │ │  BM25    │ │
│ │ 语义搜索 │ │ 关键词   │ │
│ │         │ │ 搜索     │ │
│ │ vec0索引│ │ FTS5索引 │ │
│ │ 或暴力  │ │          │ │
│ │ 回退    │ │          │ │
│ └────┬────┘ └────┬─────┘ │
│      │           │       │
│      ▼           ▼       │
│   RRF 融合算法            │
│   vector_weight=0.7       │
│   bm25_weight=0.3         │
│   rrf_k=60                │
└────────────┬─────────────┘
             │
             ▼
        排序后的 top_k 结果
```

### 9.2 向量索引自修复

vec0 虚拟表可能因 sqlite-vec 版本升级或数据损坏导致 `datatype mismatch`。当前实现包含自动修复机制:

```
_ensure_vec_index()
  │
  ├── 用零向量测试 vec0 查询
  │
  ├── 查询成功 → 索引正常
  │
  └── 查询失败 → 自动重建
        │
        ├── DROP TABLE vec_chunks
        ├── CREATE VIRTUAL TABLE vec_chunks USING vec0(...)
        ├── 从 knowledge_chunks 重新导入 embedding
        └── 记录重建日志
```

### 9.3 CRAG 聚类检索

当检索结果数量较大时,采用 CRAG (Clustered Retrieved Augmented Generation) 技术,将结果聚类后生成摘要,减少上下文窗口占用:

```
hybrid_search(query, use_crag=True)
  │
  ├── 正常混合检索 → top_k 结果
  │
  ├── 结果数 > 10 时触发 CRAG:
  │     │
  │     ├── K-Means 聚类 (k = min(sqrt(n), 5))
  │     ├── 每簇取最相关文档
  │     └── 返回聚类摘要 + 代表文档
  │
  └── 结果数 ≤ 10 时直接返回
```

### 9.4 语义分块

使用 `SemanticChunker`(而非固定长度分块),基于语义边界自动分割文档,确保每个 chunk 语义完整。

### 9.5 top_k 类型安全

LLM 工具调用时 `top_k` 可能以 float 类型传入(如 `3.0`),导致切片操作报错。所有入口方法均强制转换:

```python
def hybrid_search(self, query: str, top_k: int = 5, ...):
    top_k = int(top_k)  # 防止 LLM 传入 float
```

---

## 十、Palantir Ontology(N2)

### 10.1 设计动机

传统的关系数据库难以表达**实体间的复杂语义关系**。Palantir Ontology 的核心思想是:

> 先构建一个统一的实体关系图(Object/Link/Property),再在其上构建应用。

这使得业务知识可被多个 Agent 共享、推理、可视化。

### 10.2 数据模型

```python
# services/ontology.py
class OntologyEntity:
    id: str                      # 唯一标识
    type: str                    # 实体类型,如 "Product" / "Customer" / "Order"
    properties: dict             # 实体属性
    created_at: datetime
    updated_at: datetime

class OntologyRelation:
    source_id: str               # 源实体 ID
    target_id: str               # 目标实体 ID
    type: str                    # 关系类型,如 "purchased" / "competes_with"
    properties: dict             # 关系属性
    confidence: float            # 置信度(0-1)
```

### 10.3 核心能力

| 能力 | API 端点 | 说明 |
| :--- | :--- | :--- |
| **Schema 查询** | `GET /api/ontology/schema` | 返回所有实体类型 + 关系类型定义 |
| **邻域遍历** | `GET /api/ontology/graph?entity_type=&entity_id=` | BFS 展开指定实体的 N 跳邻域 |
| **关系增删** | `POST/DELETE /api/ontology/relations` | 手动维护关系图 |
| **自动推断** | `POST /api/ontology/infer` | 基于已有关系推断缺失关系 |
| **统计** | `GET /api/ontology/stats` | 实体数 / 关系数 / 类型分布 |
| **重载** | `POST /api/ontology/reload` | 从持久层重建内存图 |

### 10.4 F6 前端可视化

`OntologyPage` 使用 `EntityGraph` SVG 组件渲染实体关系图:
- 节点颜色按实体类型区分
- 边标签显示关系类型
- 点击节点展开属性面板
- 邻域范围可调(1-3 跳)

---

## 十一、Continuous Learning 闭环(N1)

### 11.1 闭环设计

```
用户对 AI 回复打分
  │ (thumbs_up / thumbs_down / adopted / rejected)
  ▼
POST /api/agents/feedback
  │
  ▼
存入 agent_feedback 表
  │
  ▼
定期聚合
  │ GET /api/agents/feedback/stats
  │ POST /api/agents/feedback/aggregate
  ▼
生成策略建议
  │
  ▼
写入 Procedural Memory
  │
  ▼
下次决策时参考
```

### 11.2 反馈类型

| 反馈类型 | 含义 | 应用 |
| :--- | :--- | :--- |
| `thumbs_up` | 用户点赞 | 正向强化当前策略 |
| `thumbs_down` | 用户点踩 | 标记为负面示例 |
| `adopted` | 用户采纳了建议 | 强正向信号,进入最佳实践 |
| `rejected` | 用户拒绝了建议 | 强负向信号,进入反面教材 |

### 11.3 F8 前端 UI

`FeedbackInsightPage` 展示:
- 反馈时间线(按 Agent / 意图聚合)
- 各 Agent 反馈率(正向率 / 负向率)
- 反馈驱动聚合后的策略建议
- 反馈详情表(可按 Agent / 时间筛选)

---

## 十二、可观测性(P3 + F16)

### 12.1 Prometheus 指标(14+ 项)

| 指标名 | 类型 | 标签 | 说明 |
| :--- | :--- | :--- | :--- |
| `llm_calls_total` | Counter | model, status | LLM 调用次数 |
| `llm_call_duration_seconds` | Histogram | model | LLM 耗时分布(p50/p95/p99) |
| `tool_calls_total` | Counter | tool_name, status | 工具调用次数 |
| `agent_executions_total` | Counter | agent_name, intent | Agent 执行次数 |
| `supervisor_replans_total` | Counter | - | Replan 触发次数 |
| `memory_operations_total` | Counter | operation, memory_type | 记忆操作次数 |
| `cache_hits_total` | Counter | cache_type | 缓存命中次数 |
| `cache_misses_total` | Counter | cache_type | 缓存未命中次数 |
| `api_request_duration_seconds` | Histogram | endpoint, method | API 耗时 |
| `api_requests_total` | Counter | endpoint, method, status | API 请求数 |
| `sse_active_connections` | Gauge | - | 当前 SSE 连接数 |
| `llm_pool_active_threads` | Gauge | - | LLM 线程池活跃线程 |
| `llm_pool_pending_tasks` | Gauge | - | 等待中的 LLM 任务 |
| `error_total` | Counter | error_type | 错误计数 |

### 12.2 Histograms 与分位数近似

`api/observability.py` 实现了 histogram bucket 数据到分位数的近似计算:

```python
def _histogram_percentiles(hist_data, pcts=(0.5, 0.95, 0.99)):
    """从 histogram bucket 数据近似计算分位数(线性插值)"""
    # ... 线性插值实现
```

前端 `ObservabilityPage` 展示 LLM/工具调用的 p50/p95/p99 耗时。

### 12.3 F16: LLM 线程池监控

`/api/observability/llm-pool` 端点读取 ThreadPoolExecutor 内部状态:

```python
@router.get("/llm-pool")
async def get_llm_pool_status():
    executor = get_llm_executor()
    return {
        "max_workers": executor._max_workers,
        "active_threads": len(executor._threads),
        "idle_threads": max(0, len(executor._threads) - queue_size),
        "pending_tasks": executor._work_queue.qsize(),
        "utilization": (active - idle) / max_workers,
        "is_initialized": _llm_executor is not None,
    }
```

前端 `ObservabilityPage` 用颜色编码(绿/黄/红)展示利用率,>50% 黄色、>80% 红色预警。

### 12.4 OTel 接入点

`api/observability.py` 预留了 OpenTelemetry trace 导出端点(由 OTel Collector 拉取),支持分布式追踪。

---

## 十三、工具集

### 13.1 工具清单(38 个)

| 类别 | 工具 | 数量 |
| :--- | :--- | :--- |
| **基础** | search_knowledge_base, track_order, check_inventory, get_shipping_info, process_return, analyze_comments, check_ad_performance, check_inventory_status, analyze_products, get_dashboard_summary | 10 |
| **竞品监控** | monitor_competitor_price, analyze_competitor_reviews, compare_listings | 3 |
| **定价** | suggest_pricing, simulate_promotion, calculate_crossborder_price | 3 |
| **合规检查** | check_product_compliance, check_listing_compliance, check_tax_compliance | 3 |
| **订单管理** | track_order_status, get_order_details, handle_order_exception | 3 |
| **评论洞察** | analyze_review_sentiment, extract_review_keywords, detect_review_trends, generate_review_report | 4 |
| **客户智能** | segment_customers, predict_churn, calculate_clv, generate_retention_strategy | 4 |
| **售后** | classify_after_sales_issue, generate_refund_plan, generate_return_label, suggest_compensation, escalate_issue | 5 |
| **SEO** | research_keywords, optimize_listing_seo, track_keyword_ranking | 3 |

### 13.2 工具调用安全

- 搜索结果使用 `chunk_text` 字段,兼容 `content` 字段回退
- 工具异常返回结构化错误；工具可见集合、实际调用权限、参数、副作用与超时由 ToolGateway 校验
- 写工具生成提案，经审批及幂等执行链路处理；工具结果截断时保留完整产物与提示（见 2.4）

---

## 十四、核心业务模块

### 14.1 评论分析系统

- 评论分析与回复建议使用既有业务服务和 Agent 运行时；没有接入 LangGraph StateGraph/checkpointer
- 多语言评论存储(EN/ZH/ES)+ 情感分析
- **5 维情感评分**(质量/物流/包装/客服/性价比)
- 差评预警:负面评论 ≥ 3 条自动触发通知

### 14.2 智能客服系统

- 会话管理 + 消息存储 + AI 建议回复
- 工单系统:状态流转(open/in_progress/resolved)
- 多平台支持:TikTok/Shopee/Amazon/Website

### 14.3 内容工厂

- 选题管理 + 脚本生成 + 发布日历
- 支持 video/image/text 格式
- Hook 生成器专门优化短视频前 3 秒

### 14.4 产品分析

- 产品管理 + 趋势监控 + 竞品分析
- 利润计算器:售价-成本-平台费-运费 = 净利润

### 14.5 广告优化

- 广告活动管理 + 指标追踪(ACOS/ROAS/CTR)
- 否定词管理 + 优化日志
- Human-in-the-Loop 审批机制

### 14.6 供应链管理

- 库存管理 + 低库存运营待办 + 关联补货任务
- 补货证据与提案 → 人工审批 → 本地采购草稿 → 回读核验
- 采购生命周期、指定仓库分批收货与供应商管理；真实供应商下单尚未接通

### 14.7 归因分析

- 7 种归因模型:首次/末次/线性/时间衰减/位置/Shapley/马尔可夫链
- 触点管理 + 转化事件 + 模型对比

### 14.8 因果推断

- 双重差分法(DID)/ 倾向得分匹配(PSM)/ 增量性测试
- 科学评估广告活动和策略变更的真实因果效应

---

## 十五、平台能力

### 15.1 工作流引擎

- 声明式工作流定义(YAML 风格)
- 条件分支(simpleeval 安全求值,非 eval)
- 失败重试 + 超时控制(默认 300 秒)
- **Checkpoint/Restart**：持久化完整步骤定义、参数、条件、后继、审批和上下文检查点，重启后可按编号恢复
- **审批确认**：批准后执行被批准的原步骤；失败查询可恢复，未知写入进入待核验，不盲目重放
- **记录加载**：缓存保留全部非终态工作流，旧终态记录按编号按需加载；无法恢复定义的旧记录明确报错
- **能力边界**：标记审批不意味着外部能力已接通；未接入的发布、预算调整等返回人工处理或待核验
- 10 个预注册动作处理器

**预定义工作流**:
1. 差评处理自动化:情感分析 → 回复建议 → 产品趋势检查 → 库存状态
2. 广告优化循环:扫描广告 → 识别低 ROAS → 优化关键词 → 调整预算
3. 低库存补货：检查库存 → 补货提案 → 人工审批 → 保存本地采购草稿 → 回读

### 15.2 多 Agent 协作

- 事件总线:发布/订阅模式实现 Agent 间事件通信
- 协作引擎:任务分解 + 并行执行 + 结果聚合
- **A2 Replan**:任务失败时自动重规划,记录 `replan_history`

### 15.3 安全护栏

- 敏感信息检测:密码/信用卡/SSN/银行账户
- 关键词过滤 + 正则模式匹配
- 情感路由:负面情绪自动转人工
- PII 信息自动脱敏

#### 电商安全阀(SafetyValvesEngine)

基于 `config/safety_valves.yaml` 配置,在执行电商操作前自动检查阈值:

| 安全阀类型 | 检查内容 | 默认阈值 |
| :--- | :--- | :--- |
| **广告预算** | 单日/单活动/单月预算上限 | ¥500 / ¥5000 / ¥30000 |
| **库存** | 锁单阈值、安全库存天数 | 5 件 / 7 天 |
| **价格** | 单次调价幅度、日调价次数 | ±20% / 2 次 |
| **内容发布** | 日发布上限、敏感词检查 | 10 条 / 必检 |
| **冷却期** | 同一操作间隔 | 5 分钟 |

#### 领域规则引擎

`config/domain_rules/` 存储各平台深度运营知识,Skill 执行时自动注入 LLM prompt:

| 平台 | 文件 | 核心内容 |
| :--- | :--- | :--- |
| **Amazon** | `amazon.yaml` | A10 算法因子 + COSMO 语义层 + Rufus AI 助手 + Listing 规范 + FBA 库存规则 |
| **Shopify** | `shopify.yaml` | AI Overviews 适配 + E-E-A-T + Core Web Vitals(INP)+ 结构化数据 + llms.txt |
| **Shopee** | `shopee.yaml` | Cassini 3.0 算法 + 7日动销率 + 直播权重 + 本地仓门槛 |

#### 合规规则引擎

`config/platform_rules/` 存储各平台合规红线,`guardrails.py` 在策略生成前校验:

| 平台 | 文件 | 核心内容 |
| :--- | :--- | :--- |
| **Amazon** | `amazon.yaml` | 关键词堆砌 AI 执法、Emoji 政策、后台搜索词 249 字节限制、EUDR/Data Act |
| **Shopify** | `shopify.yaml` | Cookie Consent Mode v2、IAB TCF v2.3、PCI DSS v4.0、GDPR 罚则 |
| **Shopee** | `shopee.yaml` | Cassini 3.0 惩罚规则、罚分体系、直播合规、本地仓门槛、禁售品类 |

### 15.4 数据触发器与通知

- 定时监控业务数据变化(每 30 分钟)
- 低库存/负面评论/广告异常自动触发
- 5 通道通知:Telegram/Email/Webhook/站内信/WebSocket
- 优先级路由 + 聚合去重

### 15.5 知识库自动摄入

5 种摄入源:URL 导入 / 文件导入 / 评论提取 / 聊天 FAQ / API 同步

### 15.6 质量评估体系

- LLM-as-Judge:5 维度评分(准确性/完整性/相关性/安全性/有用性)
- 幻觉检测 + 用户反馈收集 + 质量趋势追踪

### 15.7 A/B 测试框架

- 实验管理 + 确定性哈希分配
- 统计显著性:卡方检验 + z 检验
- 5 种测试类型:listing_title / ad_copy / hook / product_image / pricing

### 15.8 其他能力

| 能力 | 模块 | 说明 |
| :--- | :--- | :--- |
| 数据导出 | data_export.py | CSV/JSON + LLM 智能报告 |
| 数据管道 ETL | data_pipeline.py | 4 步管道 + 9 条质量规则 + 数据血缘 |
| 审计日志 | audit_log.py | HMAC-SHA256 签名 + 合规报告 |
| 多租户管理 | tenant.py | 租户/角色/配额等管理能力；尚未实现现有全部业务表的租户隔离 |
| 社交媒体发布 | social_publisher.py | 6 平台 Stub + 调度 + 指标 |
| Dashboard 定制 | dashboard_custom.py | 6 种 Widget + 自定义布局 |
| 批量操作 | batch_ops.py | 8 种操作 + 进度追踪 |
| 电商平台适配 | platform/ | Amazon(原生API)+ Shopify(原生API)+ Shopee + TikTok + Lazada Stub |
| 数据标准化 | platform/data_normalizer.py | 商品/订单/库存/评论标准模型,解决字段语义异构 |
| 爬虫系统 | scraper/ | Crawlee + Crawl4AI + 反爬策略 |

---

## 十六、异常处理分层(Q2)

### 16.1 优化动机

原代码中存在 30+ 处 broad `except Exception`,吞掉了所有异常,导致:
- 调试困难,不知道具体错误
- 关键错误(如数据库锁定)与可恢复错误(如 JSON 解析)被同等对待
- 无法针对性处理超时、权限、依赖缺失等

### 16.2 分层原则

```python
# ❌ 旧模式
try:
    ...
except Exception:
    logger.error("something failed")
    return None

# ✅ 新模式(分层捕获)
try:
    ...
except asyncio.TimeoutError:
    logger.warning("operation timed out, retrying...")
    return await retry_with_backoff()
except (sqlite3.Error, json.JSONDecodeError, yaml.YAMLError):
    logger.error("data integrity issue: %s", e)
    raise  # 让上层感知
except (ValueError, KeyError):
    logger.warning("invalid input: %s", e)
    return default_value
except ImportError:
    logger.error("missing dependency")
    raise
except Exception as e:
    # 兜底,记录完整 traceback
    logger.exception("unexpected error")
    raise
```

### 16.3 实施范围

| 模块 | broad `except` 数 | 修复后 |
| :--- | :--- | :--- |
| `services/multi_agent/collaboration.py` | 8 | 8 |
| `services/orchestrator.py` | 6 | 6 |
| `agents/base.py` | 4 | 4 |
| `services/ontology.py` | 5 | 5 |
| 其他模块 | 10+ | 10+ |
| **合计** | **30+** | **30+** |

### 16.4 关键异常类型

| 异常 | 优先处理理由 |
| :--- | :--- |
| `asyncio.TimeoutError` | LLM/API 超时可重试 |
| `sqlite3.Error` | 数据库问题需立即告警 |
| `json.JSONDecodeError` | 数据格式错误,需修复输入 |
| `yaml.YAMLError` | 配置文件错误,需检查配置 |
| `ImportError` | 依赖缺失,需安装 |
| `OSError` | 文件/网络问题,需重试 |
| `PermissionError` | 权限问题,需调整 |
| `KeyError` / `ValueError` | 数据结构问题,需修复 |

---

## 十七、前端架构

### 17.1 页面路由与业务导航

| 路由 | 页面 | 说明 |
| :--- | :--- | :--- |
| `/dashboard` | DashboardPage | 全局数据概览 |
| `/ai-agent` | ChatPage | AI 助手、持久事件、会话恢复与反馈 |
| `/comments` | CommentsPage | 评论管理 |
| `/customer-service` | CustomerServicePage | 智能客服 |
| `/content-factory` | ContentFactoryPage | 内容工厂 |
| `/product-analysis` | ProductAnalysisPage | 产品分析 |
| `/ad-optimization` | AdOptimizationPage | 广告优化 |
| `/attribution` | AttributionPage | 归因分析 |
| `/supply-chain` | SupplyChainPage | 供应链 |
| `/knowledge-base` | KnowledgeBasePage | 知识库 |
| `/competitor-monitor` | CompetitorMonitorPage | 竞品监控 |
| `/pricing-advisor` | PricingAdvisorPage | 定价顾问 |
| `/compliance-checker` | ComplianceCheckerPage | 合规检查 |
| `/order-manager` | OrderManagerPage | 订单管理 |
| `/comment-insight` | CommentInsightPage | 5 维评论洞察 |
| `/customer-intelligence` | CustomerIntelligencePage | 客户智能 |
| `/after-sales` | AfterSalesPage | 售后服务 |
| `/seo-advisor` | SEOAdvisorPage | SEO 顾问 |
| `/ab-test` | ABTestPage | A/B 测试 |
| `/social-publisher` | SocialPublisherPage | 社媒发布 |
| `/rules` | RulesPage | 领域规则 & 合规规则可视化 |
| `/safety-valves` | SafetyValvesPage | 安全阀配置 |
| `/collaboration` | CollaborationPage | **A2 多 Agent 协作 + Replan 时间线** |
| `/memory` | MemoryPage | **F15 四层记忆浏览器** |
| `/observability` | ObservabilityPage | **F16 Prometheus + LLM Pool 监控** |
| `/ontology` | OntologyPage | **F6 Palantir 实体关系图** |
| `/skill-market` | SkillMarketPage | Skill 市场 |
| `/benchmarks` | BenchmarkPage | 行业基准 |
| `/landing-pages` | LandingPagePreviewPage | 商品信息页 |
| `/audit` | AuditPage | F10 审计日志 |
| `/tenant` | TenantPage | F11 多租户管理 |
| `/feedback-insight` | FeedbackInsightPage | F8 反馈统计 + 聚合 |
| `/settings` | SettingsPage | 系统设置 |
| `/reports` | ReportsPage | 报告中心 |
| `/data-acquisition` | DataAcquisitionPage | 数据采集 |
| `/execution` | ExecutionPage | 任务创建/记录及工作流；旧 run 查询跳转详情 |
| `/tasks/:runId` | RunDetailPage | 独立任务详情、时间线、产物与回执 |
| `/inbox` | InboxPage | 待我处理 |
| `/approval` | ApprovalPage | 审批中心，支持 request 编号定位 |

### 17.2 ChatPage 核心设计

AI 助手通过持久任务创建与事件订阅交付分析，并保留反馈入口。请求生命周期与组件挂载生命周期分别管理：

| 特性 | 实现 | 说明 |
| :--- | :--- | :--- |
| **Markdown 渲染** | ReactMarkdown + remarkGfm | 支持表格/代码块/列表/加粗 |
| **回复显示** | content 事件与 Markdown | worker 保存完整结果后交付；可断线补读 |
| **思考状态** | onThinking 回调 | 显示"思考中..." |
| **意图识别展示** | onIntent 回调 | 显示意图 + 置信度 |
| **路由信息展示** | onRouting 回调 | 显示路由目标 |
| **停止任务** | ChatRequest + 任务取消 API | 确认前等待编号；失败可重试；受理后继续订阅至终态 |
| **刷新恢复** | 当前会话 ID + 持久 Run 查询 | 恢复历史问答和任务链接，可分页读取更早记录 |
| **请求隔离** | 每次请求独立的取消与回调状态 | 较早响应不能清除下一次请求；卸载只退出订阅 |
| **输入保护** | IME composition 检查 | 中文输入组合键不误发消息 |
| **反馈按钮** | FeedbackButtons 组件 | thumbs up/down/adopted/rejected |
| **7 个 Agent 配置** | agentConfig | 图标/颜色/名称映射 |
| **建议提示词** | 3 个固定建议 | 快捷输入 |

### 17.3 F1: API 层补全

`frontend/src/services/api.ts` 新增/扩展 6 大 API 域:

| API 域 | 关键方法 | 后端对应 |
| :--- | :--- | :--- |
| `feedbackAPI` | submit / getStats / aggregate | N1 反馈闭环 |
| `ontologyAPI` | getSchema / getGraph / addRelation / infer / getStats | N2 实体图 |
| `prometheusAPI` | getMetrics | P3 可观测性 |
| `memoryAPI` | getStats / listProfiles / listEpisodes / listEntities / listProcedural / listHandoffs / consolidate | F15 记忆 |
| `observabilityAPI` | getMetrics / getTraces / getAgentStats / getLLMPool | P3 + F16 |
| `rulesAPI` | getDomainRules / getPlatformRules / updateDomainRules / updatePlatformRules | 规则引擎 |

### 17.4 F2: 类型定义(786 行,零 any)

`frontend/src/types/index.ts` 扩展至 786 行,覆盖:
- 所有 API 响应类型
- 记忆类型(`MemoryStats` / `EpisodicMemoryEntry` / `EntityMemoryEntry` / `ProceduralApproach` / `SessionHandoffEntry` / `UserProfileDetail`)
- 协作类型(`SubTask` / `SubTaskResult` / `CollaborationSession` / `ReplanEntry` / `CollaborationResult`)
- 可观测性类型(`ObservabilityMetrics` / `AgentTrace` / `AgentStat` / `PrometheusMetrics` / `LLMPoolStatus`)
- Ontology 类型(`GraphData` / `NeighborGroup`)
- 业务领域类型(`AuditLog` / `CustomerSegment` / `Tenant` 等)

**F12 优化**:全仓 `any` 数量从 134 处降至 < 30 处,所有接口均使用精确类型。

### 17.5 F13: 性能优化

**React.memo 全面覆盖**:
- `ToastContainer` / `StatCard` / `StatusBadge`
- `EmptyState` / `Skeleton` / `EntityGraph` / `FeedbackButtons`
- 4 个图表组件(`BarChart` / `LineChart` / `PieChart` / `AreaChart`)
- `Header` / `Sidebar`

**通用 hooks 抽取(F14)**:
- `useApi`:统一 API 调用 + loading/error 状态
- `useInterval`:可控制间隔的定时器
- `useLocalStorage`:持久化本地状态
- `usePagination`:通用分页逻辑

### 17.6 实时通信

| 通道 | 实现 | 说明 |
| :--- | :--- | :--- |
| **SSE** | fetch + ReadableStream + seq 游标 | 持久事件补读、重连去重；断开订阅不取消任务 |
| **WebSocket** | 指数退避重连(最多 5 次) | 实时通知推送 + `comment_new` 事件订阅(F9) |
| **动态徽章** | 既有 badges API + 共享 inbox 缓存 | 首页与页头待处理数字统一；来源失败明确提示 |

### 17.7 全局状态(Zustand)

- `agents`:Agent 列表
- `comments`:评论列表
- `messages`：页面内消息视图，刷新时从当前会话持久任务恢复问答及链接
- `badges`:徽章计数
- `toasts`：相同通知去重，同时最多三条，自动消退；取消读取不误报网络故障
- `inbox`：独立共享缓存，汇总待办、来源错误与截断提示
- `activeTabs`:各页面 Tab 状态

### 17.8 任务工作台与数据反馈（2026-10-11）

导航按今日工作台、客户与订单、商品与库存、内容与投放、经营分析、自动化、设置与管理组织，原页面作为二级入口。

- **任务列表与详情**：状态筛选、内容/编号搜索、每页 20 条；详情直接请求指定编号。显示提案、销量依据、时间线、产物预览/JSON 下载、调用用量及可跳转采购回执。待核验状态保留部分成功回执。
- **待我处理**：聚合新任务审批/核验、历史操作审批/未成功回执、工作流审批/核验/暂停事项，分别直达任务、审批和工作流。
- **库存联动**：库存行通过 `/execution?product=...&warehouse=...` 预填补货任务；表单提供输入建议并允许手动填写。
- **数据状态**：首页、供应链区分加载、空记录与失败，保留上次成功值；首页展示各源更新时间。不可用指标显示“—”，无检测数据时不显示 100% 通过率。
- **轮询**：任务、审批和详情同源读取不重叠；隐藏页面暂停定时刷新；路线或筛选变化后旧响应不能覆盖当前内容。聊天复用全局 WebSocket。
- **窄屏与无障碍**：390 像素导航抽屉使用原生 dialog，约束焦点、支持 Escape 并在跳转后关闭；按钮换行、表格局部滚动，补充 focus-visible 与减少动画设置。

---

## 十八、数据库设计

### 18.1 关系数据库(crossagent.db)

| 表名 | 用途 | 关键字段 |
| :--- | :--- | :--- |
| `agents` | Agent 注册 | id, name, enabled, status, config |
| `customer_sessions` | 客服会话 | session_id, customer_name, platform, status |
| `customer_messages` | 客服消息 | session_id, role, content, ai_suggested_reply |
| `customer_tickets` | 客服工单 | ticket_id, session_id, priority, status |
| `ad_campaigns` | 广告活动 | campaign_id, name, platform, budget |
| `ad_metrics` | 广告指标 | campaign_id, impressions, clicks, spend, roas, acos |
| `inventory` | 库存管理 | product_id, quantity, reorder_point, status |
| `products` | 产品管理 | product_id, name, price, cost, profit_margin |
| `knowledge_chunks` | 知识库分块 | doc_id, chunk_index, content, token_count, embedding |
| `touchpoints` | 用户触点 | user_id, channel, campaign_id, cost, timestamp |
| `conversion_events` | 转化事件 | user_id, value, timestamp, product_id |
| `attribution_results` | 归因结果 | model_type, channel, weight, revenue |
| `episodic_memory` | 情景记忆 | user_id, session_id, role, content, summary, intent |
| `episodic_memory_vec` | 情景记忆向量 | id, embedding |
| `user_profiles` | 用户画像 | user_id, preferred_platforms, categories, ... |
| `procedural_memory` | 程序性记忆 | agent_name, task_type, approach, success_rate |
| `session_handoff` | 跨会话交接 | user_id, session_id, decisions, todos |
| `entity_memory` | 实体记忆 | entity_type, entity_id, properties, embedding |
| `ontology_entities` | Ontology 实体 | id, type, properties_json |
| `ontology_relations` | Ontology 关系 | source_id, target_id, type, properties_json |
| `agent_feedback` | 反馈记录(N1) | session_id, user_id, agent_name, feedback_type, comment |
| `workflow_executions` | 完整工作流执行与恢复 | id, name, status, steps_json（含定义、审批和检查点）, context_json |
| `agent_runs` | 持久 AI 任务 | id, owner, session_id, mode, request_key, fingerprint, status, checkpoint_json, result_json, budget_json, lease_owner, lease_until, cancel_requested, version |
| `run_events` | 有序事件与发布去重 | run_id, seq, payload_json, created_at, event_key |
| `run_artifacts` | 分析结果、长工具输出、补货提案与回执 | id, run_id, kind, content_json, created_at |
| `agent_work` | 业务分析与人工处理记录 | 会话、输入、上下文、结果、责任人、凭证与状态 |
| `operational_tasks` | 去重运营待办 | 异常对象、规则、证据、状态、关联 run_id |
| `audit_logs` | 审计日志 | action, actor, resource, severity, hmac_signature |
| `ab_experiments` | A/B 测试 | name, test_type, status, start/end_time |
| `quality_evaluations` | 质量评估 | agent, intent, scores_json, hallucination_flag |
| `tenants` | 租户 | id, name, plan, member_count, status |
| ... | ... | ... |

### 18.2 向量数据库(crossagent_vec.db)

| 表名 | 用途 |
| :--- | :--- |
| `comments` | 评论主表 |
| `embeddings` | 向量存储(768 维 float) |
| `vec_comments` | 虚拟向量索引(cosine 距离) |
| `agent_logs` | Agent 操作审计 |
| `chat_memory` | 聊天历史记忆 |
| `knowledge_chunks` | 知识库分块向量 |
| `vec_chunks` | 虚拟向量索引(自动修复) |

---

## 十九、Skill Market 动态沉淀(M1)

### 19.1 设计概念

"Skill Market"概念:专家在工作中沉淀的可复用技能,新用户可直接 fork 使用,类似 Shopify 模板市场。本项目在 v2.1.0 引入此能力,让 Agent 的成功工作流自动沉淀为可被其他用户复用的 Skill。

### 19.2 数据模型(3 张新表)

| 表 | 主键 | 关键字段 | 用途 |
|:---|:---|:---|:---|
| `skill_market` | `skill_id` | `name/description/category/tags/creator/version/source/skill_yaml/skill_body/usage_count/success_rate/avg_rating` | Skill 主表(builtin+market+cloned 三类来源) |
| `skill_market_versions` | `(skill_id, version)` | `skill_yaml/skill_body/changelog/created_by` | 版本历史(同一 skill_id 多版本) |
| `skill_usage_log` | `id` | `skill_id/session_id/success/feedback_type/duration_ms/error_msg` | 使用日志(用于 success_rate 计算) |

### 19.3 SkillMetadata 扩展(15 字段 = 8 旧 + 7 新)

```python
class SkillMetadata(BaseModel):
    # 既有 8 字段
    name: str
    description: str
    license: Optional[str]
    compatibility: Optional[str | dict]
    metadata: Optional[dict]
    allowed_tools: Optional[list[str]]
    phase: Optional[int]
    intent: Optional[str]
    # v2.1.0 新增 7 字段(全部可选,向后兼容)
    creator: Optional[str]          # user_id 或 'system'
    version: str = "1.0"            # 语义化版本
    category: Optional[str]         # content/ads/supply_chain/analytics/...
    tags: list[str]                 # 标签(便于搜索)
    source: str = "builtin"         # builtin / market / cloned
    usage_count: int = 0            # 调用次数
    success_rate: float = 1.0       # 成功率(0.0-1.0)
```

### 19.4 数据流:专家工作流 → Skill 沉淀 → 新用户复用

```
[专家执行任务] → [Agent 返回 summary]
       ↓
[用户给 thumbs_up 反馈]
       ↓ (api/agents.py 的 _maybe_extract_skill 异步触发)
[skill_market_service.auto_extract_from_session()]
       ↓ (LLM 1 次调用,把 task_summary + workflow_trace 压缩为 SKILL.md)
[INSERT INTO skill_market (source='market', status='draft')]
       ↓ (用户在前端 SkillMarketPage 手动 publish)
[Skill 进入"已发布"状态,可被搜索/克隆]
       ↓ (新用户在 SkillMarketPage 点击"克隆")
[INSERT INTO skill_market (source='cloned', cloned_from=原 skill_id)]
       ↓ (启动时 sync_to_loader 把 market/cloned Skill 注入 SkillLoader)
[新用户执行任务时,Specialist Agent 可 find_by_name() 加载该 Skill]
```

### 19.5 关键 API(8 端点)

| 方法 | 路径 | 用途 |
|:---|:---|:---|
| GET | `/api/skill-market/list` | 列表(支持 category/source 过滤) |
| GET | `/api/skill-market/search?q=` | 全文搜索(name/description/tags) |
| GET | `/api/skill-market/stats` | 统计(总数/分类/来源/Top 10) |
| GET | `/api/skill-market/{skill_id}` | 详情 |
| POST | `/api/skill-market/publish` | 发布新 Skill |
| POST | `/api/skill-market/{skill_id}/clone` | 克隆(fork) |
| POST | `/api/skill-market/{skill_id}/rate` | 评分(增量平均) |
| POST | `/api/skill-market/{skill_id}/usage` | 记录使用(success/failure) |

### 19.6 三层 Skill 加载(L1/L2/L3)

- **L1 目录层**:`SkillLoader._scan()` 从文件系统扫描 `skills_dir`(builtin Skill)
- **L2 指令层**:`SkillMetadata` 解析 YAML frontmatter
- **L3 资源层**:`load_body()` + `load_reference()` 加载 Skill 正文和附属资源

v2.1.0 新增 `SkillInstance.from_market_record()` 类方法,从 DB 记录构造 SkillInstance(标记 `skill_dir=None`),通过 `register_dynamic()` 注入 SkillLoader。启动时 `sync_to_loader()` 把所有 market/cloned Skill 同步到内存。

---

## 二十、领域数据飞轮 + Benchmark(M2)

### 20.1 设计概念

"领域数据飞轮"概念:让 Agent 在每次决策时有"行业基准"作为参照,避免空想。本项目在 v2.1.0 引入此能力,通过每日聚合本店历史数据形成基准线。

### 20.2 数据模型(industry_benchmarks 表)

```sql
CREATE TABLE IF NOT EXISTS industry_benchmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    category_l3 TEXT NOT NULL,      -- 三级类目(如 "Home > Kitchen > Coffee Maker")
    region TEXT NOT NULL,            -- 地域(global/us/uk/de/jp/sea/es)
    time_bucket TEXT NOT NULL,       -- 时段(daily/weekly/monthly/Q1-Q4/prime_day)
    metric_name TEXT NOT NULL,       -- 指标(ctr/cvr/acos/roas/cpc)
    p25 REAL, p50 REAL, p75 REAL, p90 REAL,  -- 分位数
    sample_size INTEGER,             -- 样本数(< 30 时不返回基准)
    source TEXT DEFAULT 'aggregated',
    updated_at REAL,
    UNIQUE(tenant_id, category_l3, region, time_bucket, metric_name)
);
```

### 20.3 数据飞轮闭环

```
       ┌────────────────────────────────────────┐
       │  业务数据(ad_metrics / orders / comments)│
       └────────────┬───────────────────────────┘
                    ↓
       ┌────────────────────────────────┐
       │  triggers.py 的 3 个新 trigger │
       │  (excellent_ad_pattern /        │
       │   positive_keyword_pattern /    │
       │   high_repeat_purchase_pattern) │
       └────────────┬─────────────────┘
                    ↓
        ┌───────────┴────────────┐
        ↓                        ↓
┌──────────────────┐   ┌─────────────────────┐
│ procedural_memory│   │ industry_benchmarks  │
│  (成功案例回流)   │   │  (daily 聚合 p25-p90) │
└──────────────────┘   └─────────────────────┘
        ↓                        ↓
        └───────────┬────────────┘
                    ↓
       ┌────────────────────────────┐
       │  Agent 决策时调用           │
       │  benchmark_service.compare  │
       │  返回 percentile_rank + verdict │
       └────────────────────────────┘
```

### 20.4 分位排名算法(线性插值)

```python
if my_value <= p25:
    rank = (my_value / p25 * 25) if p25 > 0 else 0
    verdict = "below_p25"
elif my_value <= p50:
    rank = 25 + (my_value - p25) / (p50 - p25) * 25
    verdict = "below_median"
elif my_value <= p75:
    rank = 50 + (my_value - p50) / (p75 - p50) * 25
    verdict = "above_median"
elif my_value <= p90:
    rank = 75 + (my_value - p75) / (p90 - p75) * 15
    verdict = "above_p75"
else:
    rank = 90 + (my_value - p90) / (p90 * 0.1) * 10  # 线性外推
    verdict = "above_p90"
```

### 20.5 3 个数据飞轮 triggers

| Trigger | 触发条件 | 回流目标 |
|:---|:---|:---|
| `excellent_ad_pattern` | ROAS > 5 且 Spend > 50 | `ProceduralMemory.record_approach(success=True)` |
| `positive_keyword_pattern` | 正面评论 ≥ 5 条 | 提取高频关键词写入 `entity_memory` 表 |
| `high_repeat_purchase_pattern` | 复购 ≥ 2 次的客户 | `ProceduralMemory.record_approach` 作为客户成功模式 |

### 20.6 关键 API(6 端点) 

| 方法 | 路径 | 用途 |
|:---|:---|:---|
| GET | `/api/benchmarks/list` | 列表查询(支持类目/地域/指标过滤) |
| GET | `/api/benchmarks/get` | 查询单条基准线 |
| GET | `/api/benchmarks/compare` | 本店值 vs 基准对比(返回 percentile_rank + verdict) |
| POST | `/api/benchmarks/aggregate` | 手动触发聚合(测试用) |
| GET | `/api/benchmarks/categories` | 列出有数据的类目(供前端下拉) |
| GET | `/api/benchmarks/metrics` | 列出指标 |

### 20.7 自动聚合任务

`main.py` 的 lifespan 中注册 `_benchmark_loop` asyncio task:启动后等待 5 分钟(避开启动期 LLM/DB 竞争),之后每 24 小时执行一次 `benchmark_service.aggregate_daily()`,从 `ad_metrics` 表按 platform 聚合 ctr/acos/roas/cpc 的分位数。

---

## 二十一、Agentic Landing Page(M3)

### 21.1 设计概念

"Agentic Landing Page"概念:给 AI Agent 看的商品信息页,通过 JSON-LD 结构化数据 + 自然语言打标,让 AI Agent(ChatGPT/Perplexity/Claude)能精准理解商品卖点与适用场景,从而在 AEO(AI Engine Optimization)中获得更好曝光。

### 21.2 Ontology 扩展

在 `backend/config/ontology.yaml` 中新增:

```yaml
object_types:
  landing_page:
    display_name: "智能体商品页"
    table: agentic_landing_pages
    primary_key: landing_id
    description: "给 AI Agent 看的商品信息页(JSON-LD + 自然语言打标),用于 AEO"
    properties:
      landing_id / product_id / structured_jsonld /
      natural_language_tags / image_descriptions /
      target_audience / primary_selling_points / version / generated_at

link_types:
  - name: product_has_landing_page
    source: product
    target: landing_page
    cardinality: one_to_many
    kind: foreign_key
    join: "product.product_id = agentic_landing_pages.product_id"
```

Ontology 加载后 `/api/ontology/schema` 返回 15 个 Object Types(原 14 + landing_page),`/api/ontology/graph` 可遍历到 landing_page 邻居。

### 21.3 数据模型(agentic_landing_pages 表)

```sql
CREATE TABLE IF NOT EXISTS agentic_landing_pages (
    landing_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    product_id TEXT NOT NULL,
    structured_jsonld TEXT NOT NULL,        -- JSON-LD(Product schema)
    natural_language_tags TEXT DEFAULT '[]', -- JSON: ["适合夏季户外","便携","5分钟出杯"]
    image_descriptions TEXT DEFAULT '[]',    -- JSON: [{"url", "desc", "objects"}]
    target_audience TEXT,
    primary_selling_points TEXT DEFAULT '[]',
    secondary_selling_points TEXT DEFAULT '[]',
    usage_scenarios TEXT DEFAULT '[]',
    faqs TEXT DEFAULT '[]',                  -- JSON: 预测 AI 会问的 FAQ
    version INTEGER DEFAULT 1,
    generated_by TEXT DEFAULT 'llm',
    generated_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);
```

### 21.4 LLM 4 子任务并发架构

```
[generate_landing(product_id)] 主入口
       ↓
[读 product + 读 comments(通过 orders 关联)]
       ↓
       ┌────────────────────┬────────────────────┬────────────────────┬────────────────────┐
       ↓                    ↓                    ↓                    ↓
[_extract_selling_     [_generate_natural_   [_predict_faqs]      [_describe_images]
  points]                tags]                (5 个 FAQ +          (多模态若可用,否则
 (5-8 个核心卖点,      (5-10 个短句标签,    答案,JSON 数组)      基于 name/desc 降级)
  从评论+描述提取)      5-15 字,真人语气)
       ↓                    ↓                    ↓                    ↓
       └────────────────────┴────────────────────┴────────────────────┘
                                ↓
                  [_build_jsonld] 组装 schema.org/Product
                                ↓
                  [INSERT INTO agentic_landing_pages
                   version = MAX(version) + 1]
```

**关键策略**:
- 4 个子任务用 `asyncio.gather` 并发,任一失败该字段返回 `[]`,不阻塞整体生成
- `_safe_call` 包装协程,异常隔离
- LLM 调用使用 `get_llm_no_stream()`(沿用项目约定)
- 失败兜底:`asyncio.TimeoutError` / `json.JSONDecodeError` / `Exception` 分层捕获

### 21.5 JSON-LD schema.org/Product 字段映射

```json
{
  "@context": "https://schema.org/",
  "@type": "Product",
  "name": "...",
  "category": "...",
  "description": "卖点 1 | 卖点 2 | ...",
  "brand": {"@type": "Brand", "name": "平台或店铺名"},
  "offers": {"@type": "Offer", "price": "...", "priceCurrency": "USD", "availability": "InStock"},
  "aggregateRating": {"@type": "AggregateRating", "ratingValue": "...", "reviewCount": "..."},
  "image": ["url1", "url2"],
  "additionalProperty": [
    {"@type": "PropertyValue", "name": "selling_point", "value": "..."}
  ]
}
```

### 21.6 关键 API(4 端点,挂在 ontology Router 下)

| 方法 | 路径 | 用途 |
|:---|:---|:---|
| POST | `/api/ontology/landing-page/generate?product_id=` | 生成(可带 target_audience) |
| GET | `/api/ontology/landing-page/{product_id}?version=0` | 获取(version=0 最新) |
| GET | `/api/ontology/landing-pages?limit=50` | 列表 |
| DELETE | `/api/ontology/landing-page/{landing_id}` | 删除 |

**路由声明顺序**:静态路径(`/landing-pages`、`/landing-page/generate`)必须在动态路径(`/landing-page/{product_id}`)之前声明,否则 FastAPI 会把 `landing-pages` 当作 product_id 匹配。

### 21.7 前端 LandingPagePreviewPage(F19)

- 顶部:商品选择器 + 目标受众输入 + 生成按钮(120s timeout)
- 左:JSON-LD 代码块(语法高亮 + 复制按钮)
- 右:自然语言打标(chips)+ 核心卖点(列表)+ FAQ(折叠)
- 底部:图片描述列表(若有)
- 列表:所有 Landing Page 表格(可点击切换)
- 空状态:无 Landing Page 时引导用户生成

### 21.8 AEO 适配说明

传统 SEO 优化的是 Google/Bing 等搜索引擎爬虫,而 AEO 优化的是 AI Agent 的理解能力。Agentic Landing Page 通过 3 个手段提升 AEO:

1. **结构化数据(JSON-LD)**:AI Agent 可直接解析 schema.org/Product 标准字段
2. **自然语言打标**:5-10 个真人语气的短句,匹配 AI Agent 的检索习惯
3. **FAQ 预测**:预测 AI Agent 可能问的 5 个问题并给出标准答案,当用户问 ChatGPT "推荐便携咖啡机" 时,该商品的 FAQ 答案会被 AI 引用

---


## 二十二、部署与运行

### 环境要求

- Python 3.11+
- Node.js 20.19+（20.x）或 22.12+，与 Vite 8 的 engines 要求一致

### 后端启动

```bash
cd backend
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

### 前端启动

```bash
cd frontend
npm install
npm run dev
```

### 启动生命周期

应用启动时自动执行:
1. **Skill L1 加载**:扫描 `skills/` 目录,加载所有 Skill 元数据
2. **工作流动作注册**:注册 10 个工作流动作处理器
3. **协作规则加载**:从 `collaboration_rules.yaml` 加载
4. **触发器调度**:启动 30 分钟周期的数据触发器检查
5. **数据清理**:启动 24 小时周期的过期数据清理
6. **vec0 索引检查**:验证向量索引可用性,必要时自动重建
7. **Ontology 重载**:从持久层重建内存实体图
8. **LLM 线程池初始化**:按需懒初始化
9. **持久任务 worker**：初始化新增表/字段后启动；领取 queued 和租约过期任务，关停时停止 worker。旧 worker 无法提交结果，未知写入留待核验
10. **运营扫描**：幂等注册主动扫描，把异常保存为去重待办，库存待办关联补货 Run 并等待审批

### API 文档

- Swagger UI: `http://localhost:8000/docs`
- Scalar Playground: `http://localhost:8000/scalar`
- ReDoc: `http://localhost:8000/redoc`
- Prometheus 指标: `http://localhost:8000/metrics`

### 健康检查

- 后端: `http://localhost:8000/api/health`
- 前端: `http://localhost:5173`

---

## 二十三、工作台、工作流与主动预警集成

### A. 可执行工作台

聊天由持久 Run 执行，worker 保存 `actions`、`data_card`、分析结果与业务工作记录。前端通过任务链接、ActionCard 和 DataCard 访问建议和证据；任务详情提供产物和回执。

`POST /api/approval/actions/execute` 复用既有动作执行器。查询返回业务数据；写入受支持能力、幂等账本和审批约束。尚未接通的广告变更、评论发送、退款、发布等返回人工处理或待核验，不生成伪造回执。分析完成、批准提案和业务操作完成分别记录。

### B. 工作流编排融合

聊天快捷工作流通过 `/api/workflows/{workflow_id}/execute` 创建并等待持久聊天 Run，返回结果和 run_id；声明式自动化通过 `/api/workflows/automation/{workflow_id}/execute` 调用 WorkflowEngine。

WorkflowEngine 保存完整定义与检查点，审批后执行原步骤，未知写入不重放。工作台支持按编号定位历史工作流；待审批、待核验和暂停状态汇总至 `/inbox`。

### C. 主动预警与任务关联

`services/proactive.py` 周期扫描真实本地业务记录，结果保存到 `operational_tasks`，使用异常类别、对象与规则去重；同一异常更新证据，恢复且未领取的待办可自动关闭。当前主要规则为：

- 库存数量低于指定仓库安全水位。
- 广告近 30 天 ROAS 低于 2，且至少 3 个数据日。
- 未回复的负面评论。

库存待办只关联一个补货 Run，准备提案后等待人工审批。仅新增待办通过 WebSocket 推送，避免重复提醒；默认周期 15 分钟，每次最多推送 10 条（配置来自 `config/constants.py`）。

### 验收与生产边界

2026-10-11 最新记录为后端 **135 项通过**、前端 **9 项通过**；TypeScript、Vite 生产构建和本次相关模块的定向 ESLint 检查通过。运行时阶段保存的固定契约验收报告为 **73 项通过**，是后端测试子集，不能与全量数量相加。

固定验收采用模拟模型与隔离数据库，浏览器采用本地内存模拟服务，覆盖审批、取消、刷新恢复、产物、历史分页、503 数据状态和移动端导航。未操作工作区业务数据库或真实平台。

当前仍是单工作区、SQLite 本机执行模式。多实例运行、旧业务表多租户隔离、真实模型质量与费用、外部平台写入及回执对账均需部署环境验证。未逐轮恢复模型消息，库存校验与草稿写入尚非同一库存版本事务，补货试点只交付本地草稿。

实施细节与验证材料：

- [Agent Harness 实施记录](AGENT_HARNESS_IMPLEMENTATION.md)
- [前端工作台优化记录](FRONTEND_WORKSPACE_OPTIMIZATION.md)
- [固定验收报告](HARNESS_EVAL_REPORT.json)
- [2026-10-11 优化工作总结](OPTIMIZATION_SUMMARY_2026-10-11.md)

---

## 二十四、版本历史

| 版本 | 日期 | 主要变更 |
| :--- | :--- | :--- |
| 1.0.0 | 2026-06-10 | 初始版本:7 Agent + 15 Skill + 4 层记忆 + RAG + Skills 架构 |
| 1.5.0 | 2026-06-12 | 增量优化:定时调度、安全护栏、A/B 测试、社交发布 |
| 1.8.0 | 2026-07-12 | F1-F11 前端第一轮优化:API 补全、类型扩展、新页面 |
| **2.0.0** | **2026-07-18** | **P0-P1 后端 + F12-F16 前端:7 项后端重大优化 + 16 项前端深度优化** |
| **2.1.0** | **2026-07-19** | **Skill Market 动态沉淀 + 领域数据飞轮+Benchmark + Agentic Landing Page(5 表 + 3 服务 + 3 页面)** |
| **2.2.0** | **2026-08-02** | **系统健壮性修复 + 工程化提升**:P0 修复 ENHANCE_PROMPT 导入崩溃 + 同步 LLM 阻塞事件循环(3 处改 `run_llm` 线程池);P1 统一双路由逻辑(消除 0.6 vs 0.85 阈值不一致)、修复 EpisodicMemory 连接泄漏、为 `_running_summaries` 添加 TTL 防内存泄漏、消除 Agent 双重实例化(AgentRegistry 共享单例);P2 集中魔法数字到 `config/constants.py`/`.ts`、合并重复 API 对象、修复 Sidebar badge 映射、抽出 `useToast` Hook;**遗留 3 项优化**:① `MemoryManager.get_full_context` 内同步 DB 读/写(`get_similar_episodes`/`get_user_profile`/`get_best_approaches`/`update_from_interaction` 等)改用 `_run_sync` 移出事件循环;② 流式 `record_session_episode` 持久化失败(非致命)就地兜底 warn,不再误触发 `error` 事件导致前端误判请求失败;③ `ENHANCE_PROMPT.format()` 改用 `format_map(_SafeFormatDict(...))`,防御用户输入含花括号引发的 `KeyError`,杜绝增强阶段崩溃 |
| **2.3.0** | **2026-08-02** | **功能真实性三连(A/B/C)**:① A 可执行工作台 — 流式链路下发 Agent 的 `actions`/`data` 事件,前端 `ActionCard` 可点击执行(读类直出 `TOOL_FUNCTIONS` 真实数据,写类经 `approval_engine` 审批闭环),新增 `/api/approval/actions/execute` + `services/action_executor.py`;② B 工作流编排融合 — `ChatPage` 内置快捷工作流工具条,复用 `WorkflowEngine` 真实执行并回显 `summary/actions/data`;③ C 主动预警 Agent — 新增 `services/proactive.py` 周期检测(库存/广告 ACOS/评论舆情),经 WebSocket(`notify_*`)主动推送到会话顶部预警条 |

### 2026-10-11 设计增量

执行运行时标识 `runtime-v1` 独立于上表历史产品版本，本次不另行声明新的产品发布版本。完成统一 Runtime、持久任务/事件/产物、工作流审批恢复、补货草稿试点和固定验收；随后补齐待办汇总、任务详情与分页、取消重试、会话恢复、数据状态和移动端交互。生产部署与真实平台验收尚未完成。
