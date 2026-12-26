# CrossBorder AI Agent Platform

> 跨境电商智能运营平台 — 面向 3-5 人小团队的 AI Agent 全栈解决方案

文档更新：2026-10-12。当前执行运行时：`runtime-v1`。

## AI 客服与智能选品增强

- **AI 客服**：从会话生成持久回复任务，读取会话历史、人工核验关联的本地订单及有效政策，交付买家语言草稿、中文释义和引用依据。支持政策撤回、版本冲突提示、过期建议拦截、修改反馈和人工交接工单。消息保存具有幂等键，明确显示为本地保存；当前未接通平台消息发送。
- **AI 智能选品**：支持候选手工录入、CSV 文件或文本导入、商家预算与供应约束、证据快照、硬性筛除、基准与压力情景测算以及本地试销草稿。缺失费用不按零处理，未知需求不生成市场销量，关键证据不足的候选不评分或立项。
- 重启后端会执行新增表和字段迁移，保留既有业务数据。前端入口位于“客户与订单 → AI 客服”和“商品与库存 → AI 智能选品”，旧 `/cs`、`/selection` 链接继续可用。需要重新启动或构建前端。

实施范围、操作方式和验证记录见 [客服与选品增强实施记录](docs/AI客服与智能选品增强实施记录_2026-10-12.md)。

## 架构概览

```
┌──────────────────────────────────────────────────────────────┐
│                   Frontend (React 19)                         │
│   Vite 8 · TypeScript 6 · Tailwind 4 · Zustand 5             │
│   Recharts · Framer Motion · i18next · SSE Stream            │
│   业务工作台 · 待我处理 · 任务详情 · 会话恢复                │
└──────────────────────┬───────────────────────────────────────┘
                       │ HTTP / SSE / WebSocket
┌──────────────────────┴───────────────────────────────────────┐
│                Backend (FastAPI + uvicorn)                    │
│   LangChain · Agent Runtime · sqlite-vec · text2vec          │
│   7 Agents · 15 Skills · 50+ API Modules · Prometheus/OTel  │
│   Supervisor + Replan · 四层记忆 + 整合 · RAG 混合检索        │
│   Palantir Ontology · Safety Valves · 定时调度               │
│   持久任务/事件/产物 · 幂等 · 审批恢复 · 调用预算             │
└──────────────────────┬───────────────────────────────────────┘
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
         LLM      SQLite DB    电商平台 API
     (OpenAI)   (主库+向量库)  Amazon/Shopify/Shopee/TikTok/Lazada
```

## 核心能力

| 模块 | 说明 |
|------|------|
| **AI Agent 协作** | Supervisor 任务分解、Plan-and-Execute + Replan、Conflict Detection、多 Agent 并行协作 |
| **Agent Harness** | Skill/Agent/Supervisor 共用运行时，检查工具权限、参数、副作用与调用预算 |
| **持久任务** | 后台执行、租约恢复、检查点、事件补读、幂等请求与显式取消 |
| **任务工作台** | 待我处理、任务搜索分页、独立详情、时间线、产物下载与采购回执 |
| **四层记忆 + 整合** | Working / Episodic / Semantic / Procedural + 记忆整合器 + Session Handoff 跨会话交接 |
| **RAG 混合检索** | BM25 + Vector + RRF 融合 + 查询重写 + CRAG 聚类 + vec0 自修复 |
| **Continuous Learning** | Agent 反馈收集、统计聚合、反馈驱动提示词与策略调优 |
| **Palantir Ontology** | 实体关系图 schema 查询、邻域遍历、关系增删、统计、自动推断 |
| **可观测性** | Prometheus 14 项指标、Histograms (p50/p95/p99)、LLM 线程池监控、Agent 统计 |
| **内容工厂** | AI 生成 Listing 标题/脚本/Hook、多语言文案 |
| **评论洞察** | 5 维情感评分、关键词趋势、痛点优先级、竞品对标 |
| **广告优化** | ROAS/ACOS 监控、智能调价、Human-in-the-Loop 审批 |
| **供应链** | 库存预警、补货建议、销量预测 |
| **平台连接** | Amazon/Shopify/Shopee/TikTok/Lazada 原生 API + 数据标准化 |
| **领域规则** | Amazon A10+COSMO+Rufus / Shopify AI Overviews / Shopee Cassini 3.0 |
| **安全阀** | 广告预算/库存/价格/内容发布阈值控制,电商操作安全网 |
| **定时调度** | Cron/Interval/Once 三种模式、5 任务模板、Checkpoint/Resume |
| **工作流引擎** | 声明式 YAML、Checkpoints、审批确认、10 个动作处理器 |

## 运营闭环与能力边界

系统按七个业务主入口组织：今日工作台、客户与订单、商品与库存、内容与投放、经营分析、自动化、设置与管理。原有页面保留为二级入口。

- 写操作具有幂等键、执行记录和可查询状态；审批、实际执行和结果核验分别记录。
- 平台未接通时返回结构化不可用状态，系统不会回退为样例数据或伪造外部回执。
- 订单收入按原币种汇总，不直接合计不同币种。
- 主动扫描把低库存、近 30 天低 ROAS 和未回复负面评论保存为去重待办，支持领取、分配、暂缓和关闭。
- 采购单支持草稿、提交、确认、在途、部分收货、已收货和取消；收货只更新指定仓库库存。
- Agent 对话保存会话、输入、页面上下文、结果、责任人和人工处理凭证；反馈包括赞、踩、采纳、拒绝、数据不对、建议不适用、执行失败和效果不佳。
- 对话通过持久任务执行，支持租约恢复、事件补读、显式取消和预算限制。自动化执行页提供任务记录与补货审批；审批后保存并回读核验采购草稿。

运行时实施、配置和验收说明见 [Agent Harness 实施记录](docs/AGENT_HARNESS_IMPLEMENTATION.md)，用户可见变化见 [前端工作台优化记录](docs/FRONTEND_WORKSPACE_OPTIMIZATION.md)。

真实平台发布、退款、广告写入、社媒互动数据和物流面单仍依赖外部接口、凭证和权限。未接通时系统提供人工处理或待核验路径，不显示为已完成。

## 任务与工作台使用

1. 打开 **自动化执行 → 任务**，输入商品 ID、仓库及覆盖天数；也可从库存行发起补货分析，自动带入商品与仓库。
2. 查看库存、近 30 天销量、在途采购、建议数量与数据依据。缺少销量时会注明安全库存规则；多仓销量无法分配时不会生成仓库销量预测。
3. 审查提案后点击“批准并保存采购草稿”。保存前再次核对库存、在途、成本和提案时效；变化后需要重新分析。
4. 在 `/tasks/:runId` 查看任务时间线、产物预览/JSON 下载和采购回执。采购编号可直达业务记录；交付物是本地草稿，尚未向供应商下单。
5. 在 `/inbox` 集中处理 AI 任务审批、历史操作审批、结果待核验和工作流审批/暂停事项。首页与页头共享待办缓存。

任务列表支持状态筛选、内容/编号搜索和每页 20 条分页。旧 `/execution?run=...` 链接兼容跳转到详情，指定任务不受最近 50 条列表限制。

聊天刷新后可恢复当前会话的持久任务与问答记录。关闭页面只断开订阅；“停止”显式请求取消，创建确认前取消会等待任务编号，取消失败可以重试。服务端受理取消后仍需等待任务终态，已发出的写入可能需要核验。

首页与供应链区分加载、空记录和读取失败，保留上次成功值；首页显示数据源更新时间。无法读取的指标显示“—”。移动端提供导航抽屉，中文输入组合键不会误发消息。

## 技术栈

### 后端

- **框架**: FastAPI 0.115 + uvicorn
- **AI/LLM**: LangChain + LangChain-OpenAI；当前使用自建持久任务与工作流引擎，LangGraph 仅为依赖，尚未接入 checkpointer
- **向量检索**: sqlite-vec + text2vec (混合检索:BM25 + vec0 + RRF 融合)
- **可观测性**: prometheus_client(14+ 指标、Histograms、分位数近似)+ OpenTelemetry trace
- **LLM 调度**: 独立 ThreadPoolExecutor(避免阻塞事件循环、可监控利用率)
- **数据**: SQLite (WAL 模式,主库+向量库) + Pandas + scikit-learn + statsmodels
- **安全**: python-jose + passlib + 分层异常处理
- **爬虫**: Crawlee + Crawl4AI + Playwright

### 前端

- **框架**: React 19 + TypeScript 6 (strict mode)
- **构建**: Vite 8 (代码分割 + vendor chunk 拆分)
- **样式**: Tailwind CSS 4
- **状态管理**: Zustand 5 (selector 订阅)
- **图表**: Recharts 3
- **动画**: Framer Motion 12
- **可视化**: EntityGraph (SVG 关系图) + Recharts 仪表盘
- **国际化**: i18next + react-i18next
- **请求与交互**: 轮询同源请求不重叠、隐藏页面暂停定时刷新、旧响应隔离、通知去重、键盘焦点与减少动画支持

## 快速开始

### 环境要求

- Python 3.11+
- Node.js 20.19+（20.x）或 22.12+（Vite 8 的版本要求）
- OpenAI API Key(或任意 OpenAI 兼容 LLM API)

### 后端启动

```bash
cd backend

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env,填入 LLM_API_URL、LLM_API_KEY、LLM_MODEL

# 启动服务
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

需要本地演示样例时，可在 backend 目录单独执行 `python seed_demo_data.py`。

启动时自动初始化新增任务表及所需字段，保留既有业务表与数据，并启动后台任务 worker。已有部署更新后需重启后端与前端。需要模型的任务在模型未有效配置时失败，不使用演示回复代替结果。

后端服务启动后访问:
- API 文档: http://localhost:8000/docs
- Scalar Playground: http://localhost:8000/scalar
- 健康检查: http://localhost:8000/api/health
- Prometheus 指标: http://localhost:8000/metrics

### 前端启动

```bash
cd frontend

# 安装依赖
npm install

# 配置环境变量
cp .env.example .env

# 开发模式
npm run dev

# 生产构建
npm run build
npm run preview
```

前端开发服务器: http://localhost:5173

## 环境变量

### 后端 (.env)

| 变量 | 说明 | 配置与回退 |
|------|------|--------|
| `LLM_API_URL` | OpenAI 兼容 LLM API 地址 | 按服务商填写；示例文件为空 |
| `LLM_API_KEY` | LLM API 密钥 | - |
| `LLM_MODEL` | 标准模型名称 | 按服务商填写；示例文件为空 |
| `LLM_MODEL_FAST` | fast 档模型 | 空值继承 `LLM_MODEL` |
| `LLM_MODEL_DEEP` | deep 档模型 | 空值继承 `LLM_MODEL` |
| `LLM_TEMPERATURE` | 生成温度 | 示例为 0.3；Settings 默认 0.7 |
| `LLM_MAX_TOKENS` | 最大 token 数 | 4096 |
| `DB_PATH` | 主数据库路径 | ./data/crossagent.db |
| `VEC_DB_PATH` | 向量数据库路径 | ./data/crossagent_vec.db |
| `LLM_MAX_WORKERS` | LLM 专用线程池大小 | 8 |
| `AGENT_LOCAL_OWNER` | 无认证中间件时的本地任务归属 | `local_user` |
| `DEBUG` | 调试模式 | false |

聊天请求可在 `context.model_profile` 中选择 `fast`、`standard` 或 `deep`，默认 `standard`。任务默认预算为 16 次模型调用、40 次工具调用、100,000 token 预留及每次领取 300 秒执行时间。调用预算在检查点累计；token 为估算预留，并非实际计费值，当前没有货币金额限额。

### 前端 (.env)

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `VITE_API_BASE_URL` | 后端 API 地址 | http://localhost:8000/api |
| `VITE_WS_URL` | WebSocket 地址 | ws://localhost:8000/ws |

## 项目结构

```
crossborder/
├── backend/
│   ├── main.py                       # FastAPI 入口,生命周期管理
│   ├── websocket.py                  # WebSocket 实时推送
│   ├── requirements.txt
│   ├── agents/                       # 7 个专业 Agent
│   │   ├── base.py                   # BaseAgent + 统一工具循环 + 分层异常
│   │   ├── analytics_agent.py        # 分析 Agent
│   │   ├── content_agent.py          # 内容生成 Agent
│   │   ├── customer_service_agent.py # 智能客服
│   │   ├── general_agent.py          # 通用兜底
│   │   ├── marketing_agent.py        # 营销 Agent
│   │   └── supply_chain_agent.py     # 供应链 Agent
│   ├── api/                          # 50+ API 路由模块
│   │   ├── runs.py                   # 持久任务、待办、事件、时间线与产物
│   │   ├── stream.py                 # 兼容 SSE 入口，订阅持久任务
│   │   ├── memory.py                 # 8 端点:四层记忆浏览 + 整合
│   │   ├── observability.py          # 5 端点:Prometheus + LLM Pool 监控
│   │   ├── ontology.py               # 7+4 端点:Palantir 实体关系图 + v2.1.0 Agentic Landing Page
│   │   ├── agents.py                 # Agent 反馈 + 统计 + 聚合(v2.1.0 集成 auto_extract)
│   │   ├── collaboration.py          # Supervisor 多 Agent 协作
│   │   ├── skill_market.py           # v2.1.0:8 端点,Skill 发布/搜索/克隆/评分
│   │   ├── benchmarks.py             # v2.1.0:6 端点,行业基准线查询与对比
│   │   └── ...                       # 其他业务 API
│   ├── services/                     # 40+ 业务服务
│   │   ├── agent_runtime.py          # 统一模型循环、工具网关与预算
│   │   ├── run_store.py              # SQLite 队列、租约、事件与产物
│   │   ├── run_worker.py             # 后台领取任务、心跳与恢复
│   │   ├── replenishment.py          # 补货提案、审批后草稿与回读
│   │   ├── attention_inbox.py        # 跨来源待办汇总
│   │   ├── orchestrator.py           # Agent 编排器(Plan-Execute-Replan)
│   │   ├── memory.py                 # 四层记忆 + 整合器 + Session Handoff
│   │   ├── knowledge_base.py         # RAG 混合检索 + CRAG 聚类 + vec0 自修复
│   │   ├── ontology.py               # Palantir Ontology 服务
│   │   ├── guardrails.py             # 安全护栏 + SafetyValves
│   │   ├── workflow_engine.py        # 声明式工作流(Checkpoint/Resume)
│   │   ├── continuous_learning.py    # 反馈驱动学习闭环
│   │   ├── skill_market.py           # v2.1.0:Skill Market 服务(publish/clone/auto_extract)
│   │   ├── benchmark_service.py      # v2.1.0:行业基准线聚合与对比服务
│   │   ├── agentic_landing.py        # v2.1.0:Agentic Landing Page 生成服务(LLM 4 子任务并发)
│   │   └── ...                       # 其他业务服务
│   ├── skills/                       # 15 个 Skill 模块
│   ├── evals/                        # 固定 Harness 验收集与报告生成
│   ├── tests/                        # 隔离数据库下的后端回归
│   ├── utils/
│   │   ├── llm_executor.py           # LLM 专用线程池(独立、可监控)
│   │   ├── llm_client.py             # LLM 客户端(限流/重试/缓存)
│   │   └── ...
│   └── data/                         # SQLite 数据库文件
├── frontend/
│   ├── src/
│   │   ├── App.tsx                   # 路由、懒加载与错误边界
│   │   ├── pages/                    # 业务页面
│   │   │   ├── ChatPage.tsx          # AI 助手、请求取消与会话恢复
│   │   │   ├── InboxPage.tsx         # 待我处理
│   │   │   ├── RunDetailPage.tsx     # 独立任务详情、时间线与产物
│   │   │   ├── MemoryPage.tsx        # 四层记忆浏览器(7 统计 + 4 Tab)
│   │   │   ├── ObservabilityPage.tsx # Prometheus 仪表盘 + LLM 池
│   │   │   ├── OntologyPage.tsx      # 实体关系图浏览
│   │   │   ├── CollaborationPage.tsx # Replan 时间线 + 黑板快照
│   │   │   ├── CommentInsightPage.tsx# 5 维情感分析
│   │   │   ├── SkillMarketPage.tsx   # v2.1.0:Skill 市场浏览/搜索/克隆
│   │   │   ├── BenchmarkPage.tsx     # v2.1.0:行业基准对比 + Recharts 分位图
│   │   │   ├── LandingPagePreviewPage.tsx # v2.1.0:Agentic Landing Page 预览/生成
│   │   │   └── ...                   # 其他业务页面
│   │   ├── components/
│   │   │   ├── EntityGraph.tsx       # SVG 关系图可视化
│   │   │   ├── FeedbackButtons.tsx   # AI 回复反馈按钮
│   │   │   ├── Skeleton.tsx          # 骨架屏
│   │   │   ├── charts/               # 折线/柱状/饼图/面积图
│   │   │   └── layout/               # Header/Sidebar(全部 memo)
│   │   ├── services/                 # API / SSE / WebSocket
│   │   │   ├── runs.ts               # 任务 API、幂等创建与事件补读
│   │   │   └── chatRequest.ts        # 单次聊天请求与取消生命周期
│   │   ├── store/                    # Zustand 状态管理
│   │   ├── types/                    # TypeScript 类型定义(786+ 行,零 any)
│   │   └── locales/                  # i18n 语言资源
│   ├── tests/                        # 事件恢复与取消逻辑测试
│   └── vite.config.ts
├── docs/
│   ├── DESIGN.md                     # 系统设计文档
│   ├── AGENT_HARNESS_IMPLEMENTATION.md
│   └── FRONTEND_WORKSPACE_OPTIMIZATION.md
└── README.md                         # 本文件
```

## Agent 体系

| Agent | 职责 | 路由模式 |
|-------|------|----------|
| Supervisor | 任务分解、Agent 调度、Replan、质量评估 | Plan-and-Execute + Replan |
| Customer Service | 智能客服、会话管理、工单 | 完整 Agent |
| Analytics | 数据看板解读、归因分析 | 部分 Skill + 工具 |
| Marketing | 评论管理、广告优化、内容生成 | 完整 Agent |
| Supply Chain | 库存管理、补货建议 | 完整 Agent |
| General | 通用兜底对话 | 完整 Agent |

## 推理链路

```
用户输入 → 持久 Run → worker 领取 → 指代消解 → 意图分类(TF-IDF+LLM融合)
    → 记忆注入(画像/历史/推荐工具)
    → Skill / Agent / 复合任务 Supervisor
    → 统一 Runtime + 工具权限、协议与累计调用预算
    → 产物保存 → 持久事件与结果交付
    → 反馈收集 → Continuous Learning 闭环
```

关键特性:
- **执行进度**: 展示实际路由、工具和业务事件，不将模型内部推理作为回复
- **Plan-and-Execute + Replan**: Supervisor 分解任务为 SubTask(含 `expected_outcome`),失败时自动 Replan 并记录历史
- **记忆注入**: 用户画像 + 历史对话 + 工具推荐注入 System Prompt
- **查询重写**: HyDE 假设性答案 + 子查询扩展
- **语义缓存**: 保留既有缓存能力；上下文相关的 Agent 决策关闭查询文本缓存，避免复用过期业务结果
- **结构化输出**: Pydantic 模型 + JSON 修复兜底
- **反馈闭环**: 用户对 AI 回复的反馈(thumbs up/down)被聚合统计,用于策略调优

## 验证与当前限制

```bash
# 后端全量回归与固定契约验收
cd backend
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q
python evals/run_harness_eval.py

# 从 backend 目录进入前端
cd ../frontend
npm test
npm run build
```

2026-10-11 最新实施记录：后端 **135 项通过**、前端 **9 项通过**，TypeScript、Vite 生产构建及本次相关模块的定向 ESLint 检查通过。[固定验收报告](docs/HARNESS_EVAL_REPORT.json)记录运行时阶段 **73 项通过**，属于后端测试子集，不与全量结果相加。浏览器验证使用本地内存模拟服务，覆盖审批、取消、刷新恢复、产物、历史分页、数据失败状态和窄屏导航；测试没有操作工作区业务数据库或真实平台。

- 当前为单工作区应用。任务归属来自服务端 `request.state.user_id`，未提供认证中间件时回退到 `AGENT_LOCAL_OWNER`；请求体不能指定身份。历史业务表尚未完成多租户隔离，历史审批/工作流只向本地工作区身份汇总。
- SQLite 支持本机队列恢复与租约隔离，多实例部署及外部写入对账尚未生产验收。聊天完整结果保存前中断可能重新进行只读分析，尚未逐轮恢复模型消息。
- 库存重新校验与采购草稿写入尚非同一库存版本事务；多仓销量、店铺维度和缺少币种的成本数据均有明确能力限制。
- 真实模型效果、实际费用和真实平台端到端结果仍需部署环境验收；现有自动化测试不能据此证明生产成功率或成本改善。

## 项目文档

- [系统设计](docs/DESIGN.md)
- [2026-10-11 优化工作总结](docs/OPTIMIZATION_SUMMARY_2026-10-11.md)

## License

MIT
