from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class BaseResponse(BaseModel):
    success: bool = Field(default=True, description="请求是否成功")
    message: str = Field(default="操作成功", description="响应消息")


class DataResponse(BaseModel):
    success: bool = Field(default=True, description="请求是否成功")
    data: Any = Field(default=None, description="响应数据")


class ErrorResponse(BaseModel):
    success: bool = Field(default=False, description="请求是否成功")
    error: str = Field(..., description="错误信息")
    detail: Optional[str] = Field(default=None, description="错误详情")


# --- Request Models (needed by API routes) ---

class CommentInput(BaseModel):
    id: Optional[str] = Field(default=None, description="评论 ID（可选）")
    content: str = Field(description="评论内容")
    platform: str = Field(description="平台 tiktok/shopee/amazon")
    language: str = Field(default="en", description="语言代码")


class ChatInput(BaseModel):
    content: str = Field(..., description="用户消息内容", min_length=1)
    agent_context: str = Field(default="", description="Agent 上下文")


class HumanReviewInput(BaseModel):
    action: str = Field(description="审核动作 approve/reject")
    reply: Optional[str] = Field(default=None, description="审核回复")


class KBDocumentInput(BaseModel):
    title: str = Field(..., description="文档标题", min_length=1)
    content: str = Field(..., description="文档内容", min_length=1)
    category: str = Field(default="general", description="分类")
    tags: list[str] = Field(default_factory=list, description="标签列表")


class AIScriptRequest(BaseModel):
    topic: str = Field(..., description="主题关键词", min_length=1)
    platform: str = Field(default="tiktok", description="平台 tiktok/shopee/amazon")
    language: str = Field(default="zh", description="语言代码")


# --- Health ---

class HealthResponse(BaseModel):
    status: str = Field(description="服务状态 ok/degraded/down")
    version: str = Field(default="0.2.0", description="API 版本号")
    uptime_seconds: float = Field(default=0, description="服务运行时间（秒）")
    llm_configured: bool = Field(default=False, description="LLM 是否已配置 API Key")


# --- Agents ---

class AgentInfo(BaseModel):
    id: str = Field(description="Agent ID")
    name: str = Field(description="Agent 内部名称")
    display_name: str = Field(description="Agent 显示名称")
    description: str = Field(default="", description="Agent 功能描述")
    supported_intents: list[str] = Field(default_factory=list, description="支持的意图类别")
    enabled: bool = Field(default=True, description="是否启用")
    status: str = Field(default="running", description="运行状态 running/stopped")


class AgentListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[AgentInfo] = Field(default_factory=list, description="Agent 列表")


# --- Comments ---

class CommentItem(BaseModel):
    id: str = Field(description="评论 ID")
    platform: str = Field(description="平台 tiktok/shopee/amazon")
    author: str = Field(description="评论者")
    content: str = Field(description="评论内容")
    language: str = Field(default="en", description="语言代码")
    sentiment: str = Field(default="neutral", description="情感 positive/neutral/negative")
    timestamp: str = Field(default="", description="评论时间")
    replied: bool = Field(default=False, description="是否已回复")
    reply_draft: Optional[str] = Field(default=None, description="回复草稿")


class CommentAnalyzeResult(BaseModel):
    sentiment: str = Field(description="情感分析结果")
    intent: str = Field(default="", description="评论意图")
    reply_draft: str = Field(default="", description="AI 生成的回复草稿")
    requires_human: bool = Field(default=False, description="是否需要人工处理")
    guardrails_passed: bool = Field(default=True, description="是否通过安全护栏")
    comment_id: Optional[str] = Field(default=None, description="评论 ID")


class CommentListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[CommentItem] = Field(default_factory=list)


class CommentAnalyzeResponse(BaseModel):
    success: bool = Field(default=True)
    data: CommentAnalyzeResult = Field(default_factory=CommentAnalyzeResult)


class CommentReplyResponse(BaseModel):
    success: bool = Field(default=True)
    comment_id: str = Field(description="已回复的评论 ID")


class SentimentChartResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list, description="情感趋势数据 [{date, positive, neutral, negative}]")


# --- Chat / AI Gen ---

class ChatRequest(BaseModel):
    content: str = Field(..., description="用户消息内容", min_length=1)
    agent_context: str = Field(default="", description="Agent 上下文")


class ChatResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="AI 回复 {agent, intent, summary, data, suggestions, actions}")


class ChatHistoryResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list, description="对话历史 [{role, content}]")


class AiGenerateRequest(BaseModel):
    input_type: str = Field(..., description="输入类型")
    input_value: str = Field(..., description="输入值")
    platform: str = Field(default="tiktok", description="目标平台")
    style: str = Field(default="professional", description="风格")


# --- Dashboard ---

class DashboardMetricsResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="仪表盘指标 {pendingComments, autoReplyRate, activeSessions, todaySales, adSpend, acos, customerSatisfaction}")


class ChartDataResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list, description="图表数据")


# --- Workflows ---

class WorkflowDefinition(BaseModel):
    id: str = Field(description="工作流 ID")
    name: str = Field(description="工作流名称")
    description: str = Field(default="", description="工作流描述")
    trigger: str = Field(default="", description="触发条件")


class WorkflowExecuteResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="工作流执行结果 {id, status, steps, ...}")


class WorkflowExecutionItem(BaseModel):
    id: str = Field(description="执行 ID")
    name: str = Field(description="工作流名称")
    status: str = Field(description="执行状态")
    steps: list[dict] = Field(default_factory=list)
    created_at: float = Field(default=0)


class WorkflowExecutionListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


class QuickWorkflowItem(BaseModel):
    id: str = Field(description="快捷工作流 ID")
    name: str = Field(description="名称")
    icon: str = Field(default="Zap", description="图标")
    description: str = Field(default="", description="描述")
    prompt: str = Field(default="", description="预设提问")


class QuickWorkflowListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[QuickWorkflowItem] = Field(default_factory=list)


# --- Knowledge Base ---

class KnowledgeDoc(BaseModel):
    id: int = Field(description="文档 ID")
    title: str = Field(description="标题")
    content: str = Field(description="内容")
    category: str = Field(default="general", description="分类")
    tags: list[str] = Field(default_factory=list, description="标签")
    created_at: str = Field(default="", description="创建时间")


class KnowledgeSearchResult(BaseModel):
    id: int = Field(description="文档 ID")
    title: str = Field(description="标题")
    content: str = Field(description="匹配内容片段")
    score: float = Field(description="相似度分数")
    category: str = Field(default="")


class KnowledgeListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[KnowledgeDoc] = Field(default_factory=list)


class KnowledgeSearchResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[KnowledgeSearchResult] = Field(default_factory=list)


class KnowledgeAddRequest(BaseModel):
    title: str = Field(..., description="文档标题", min_length=1)
    content: str = Field(..., description="文档内容", min_length=1)
    category: str = Field(default="general", description="分类")
    tags: list[str] = Field(default_factory=list, description="标签列表")


# --- Observability ---

class ObservabilityMetrics(BaseModel):
    total_requests: int = Field(default=0, description="总请求数")
    total_errors: int = Field(default=0, description="总错误数")
    total_tool_calls: int = Field(default=0, description="总工具调用数")
    total_llm_tokens: int = Field(default=0, description="总 Token 消耗")
    avg_latency_ms: float = Field(default=0, description="平均延迟(ms)")
    p95_latency_ms: float = Field(default=0, description="P95 延迟(ms)")
    error_rate: float = Field(default=0, description="错误率")
    uptime_seconds: float = Field(default=0, description="运行时间(秒)")


class AgentTraceItem(BaseModel):
    trace_id: str = Field(description="追踪 ID")
    agent_name: str = Field(description="Agent 名称")
    intent: str = Field(description="意图类别")
    user_input: str = Field(default="", description="用户输入(截断)")
    response: str = Field(default="", description="响应(截断)")
    latency_ms: float = Field(default=0, description="延迟(ms)")
    tool_calls: list[dict] = Field(default_factory=list)
    error: str = Field(default="")


class AgentStatsItem(BaseModel):
    name: str = Field(description="Agent 名称")
    count: int = Field(default=0, description="请求次数")
    errors: int = Field(default=0, description="错误次数")
    avg_latency_ms: float = Field(default=0, description="平均延迟(ms)")


class ObservabilityMetricsResponse(BaseModel):
    success: bool = Field(default=True)
    data: ObservabilityMetrics = Field(default_factory=ObservabilityMetrics)


class ObservabilityTracesResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[AgentTraceItem] = Field(default_factory=list)


class ObservabilityAgentsResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[AgentStatsItem] = Field(default_factory=list)


# --- Collaboration ---

class CollaborationRequest(BaseModel):
    user_input: str = Field(..., description="用户请求内容", min_length=1)
    session_id: str = Field(default="", description="会话 ID")


class SubtaskResult(BaseModel):
    id: str = Field(description="子任务 ID")
    agent: str = Field(description="执行的 Agent")
    description: str = Field(description="子任务描述")
    status: str = Field(description="状态 completed/failed/pending")
    result: dict = Field(default_factory=dict)
    error: str = Field(default="")


class CollaborationResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="协作结果 {session_id, summary, subtask_results, duration_ms}")


# --- Approval ---

class ApprovalItem(BaseModel):
    id: str = Field(description="审批 ID")
    agent: str = Field(description="发起 Agent")
    action_type: str = Field(description="操作类型")
    description: str = Field(description="操作描述")
    risk_level: str = Field(description="风险级别 low/medium/high/critical")
    created_at: float = Field(description="创建时间")
    status: str = Field(description="审批状态 pending/approved/rejected")


class ApprovalListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[ApprovalItem] = Field(default_factory=list)


class SubmitApprovalRequest(BaseModel):
    agent: str = Field(default="general", description="发起 Agent")
    action_type: str = Field(default="action", description="操作类型")
    description: str = Field(..., description="操作描述", min_length=1)
    params: dict = Field(default_factory=dict, description="操作参数")
    risk_level: str = Field(default="low", description="风险级别 low/medium/high/critical")


class ApprovalActionRequest(BaseModel):
    request_id: str = Field(..., description="审批请求 ID")
    reviewer: str = Field(default="admin", description="审批人")
    note: str = Field(default="", description="审批备注")


# --- Badges ---

class BadgeCounts(BaseModel):
    notifications: int = Field(default=0, description="通知数")
    csTickets: int = Field(default=0, description="客服工单数")
    pendingComments: int = Field(default=0, description="待处理评论数")
    lowStock: int = Field(default=0, description="低库存预警数")


class BadgeCountsResponse(BaseModel):
    success: bool = Field(default=True)
    data: BadgeCounts = Field(default_factory=BadgeCounts)


# --- Stream ---

class StreamChatRequest(BaseModel):
    content: str = Field(..., description="用户消息内容", min_length=1)
    session_id: str = Field(default="default", description="会话 ID")


# --- Scheduler ---

class SchedulerStartRequest(BaseModel):
    platform: str = Field(..., description="目标平台 tiktok/shopee/amazon")
    product_urls: list[str] = Field(..., description="产品 URL 列表")
    interval_minutes: int = Field(default=60, ge=10, description="抓取间隔(分钟)")
    max_reviews_per_run: int = Field(default=20, ge=1, le=100, description="每次最多抓取评论数")


class SchedulerStatusResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="调度器状态")


# --- Guardrails ---

class GuardrailCheckResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="安全检测结果 {passed, reason, risk_level}")


class GuardrailStatsResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="安全统计 {total_checks, blocks, pass_rate}")


# --- Events ---

class EventLogItem(BaseModel):
    id: int = Field(description="事件 ID")
    event_type: str = Field(description="事件类型")
    source: str = Field(description="事件来源")
    data: dict = Field(default_factory=dict, description="事件数据")
    timestamp: float = Field(description="时间戳")


class EventListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[EventLogItem] = Field(default_factory=list)


# --- Charts (Shared) ---

class ChartMetricItem(BaseModel):
    value: float = Field(description="指标值")
    label: str = Field(description="标签")
    color: Optional[str] = Field(default=None, description="颜色")
    trend: Optional[float] = Field(default=None, description="趋势值")
    trend_is_positive: Optional[bool] = Field(default=None, description="趋势方向")


# --- Customer Service ---

class CustomerServiceSession(BaseModel):
    id: str = Field(description="会话 ID")
    customer_name: str = Field(default="", description="客户名称")
    email: str = Field(default="", description="邮箱")
    platform: str = Field(default="", description="平台")
    status: str = Field(default="active", description="状态 active/pending/closed")
    created_at: str = Field(default="", description="创建时间")
    last_message_at: str = Field(default="", description="最后消息时间")


class CustomerServiceMessageItem(BaseModel):
    id: str = Field(description="消息 ID")
    session_id: str = Field(description="会话 ID")
    role: str = Field(description="角色 user/agent/assistant")
    content: str = Field(description="消息内容")
    language: str = Field(default="en", description="语言")
    created_at: str = Field(default="", description="创建时间")


class CustomerServiceTicketItem(BaseModel):
    id: str = Field(description="工单 ID")
    session_id: str = Field(description="关联会话 ID")
    subject: str = Field(description="工单主题")
    priority: str = Field(default="normal", description="优先级 low/normal/high/urgent")
    status: str = Field(default="open", description="状态 open/in_progress/resolved")
    created_at: str = Field(default="", description="创建时间")


class CustomerServiceStatsResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="客服统计 {total_sessions, active_sessions, total_messages, avg_response_time, total_tickets, resolved_tickets}")


# --- Ad Optimization ---

class AdCampaignItem(BaseModel):
    id: str = Field(description="广告活动 ID")
    name: str = Field(description="名称")
    platform: str = Field(description="平台")
    budget: float = Field(default=0, description="预算")
    start_date: str = Field(default="", description="开始日期")
    status: str = Field(default="active", description="状态 active/paused/completed")


class AdMetricsResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list, description="广告指标列表")


class AdCampaignListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[AdCampaignItem] = Field(default_factory=list)


# --- Supply Chain ---

class InventoryAlertItem(BaseModel):
    product_id: str = Field(description="产品 ID")
    product_name: str = Field(description="产品名称")
    quantity: int = Field(default=0, description="库存数量")
    reorder_point: int = Field(default=0, description="补货点")
    status: str = Field(default="in_stock", description="状态 in_stock/low_stock/out_of_stock")


class PurchaseOrderItem(BaseModel):
    id: str = Field(description="采购单 ID")
    product_id: str = Field(description="产品 ID")
    product_name: str = Field(description="产品名称")
    quantity: int = Field(default=0, description="数量")
    supplier: str = Field(default="", description="供应商")
    total_cost: float = Field(default=0, description="总成本")
    status: str = Field(default="pending", description="状态 pending/approved/shipped/received")


class InventoryListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


class InventoryAlertResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list, description="低库存预警列表")


class ForecastListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list, description="销售预测列表")


class PurchaseOrderListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


# --- Product Analysis ---

class ProductAnalysisItem(BaseModel):
    id: str = Field(description="产品 ID")
    name: str = Field(description="产品名称")
    platform: str = Field(default="", description="平台")
    price: float = Field(default=0, description="售价")
    cost: float = Field(default=0, description="成本")
    category: str = Field(default="", description="分类")
    status: str = Field(default="active", description="状态")
    created_at: str = Field(default="", description="创建时间")


class ProductTrendItem(BaseModel):
    id: int = Field(description="趋势记录 ID")
    product_id: str = Field(description="产品 ID")
    trend_score: float = Field(default=0, description="趋势分数")
    sales_volume: int = Field(default=0, description="销量")
    competition_level: str = Field(default="medium", description="竞争程度 low/medium/high")


class ProductListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


class ProductTrendResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


class ProfitCalcResponse(BaseModel):
    success: bool = Field(default=True)
    data: dict = Field(description="利润计算结果 {revenue, cost, platform_fee, shipping_cost, net_profit, profit_margin}")


# --- Content Factory ---

class ContentTopicItem(BaseModel):
    id: int = Field(description="话题 ID")
    topic: str = Field(description="话题内容")
    platform: str = Field(default="", description="平台")
    priority: str = Field(default="normal", description="优先级 low/normal/high")
    status: str = Field(default="pending", description="状态 pending/in_progress/completed")
    created_at: str = Field(default="", description="创建时间")


class ContentScriptItem(BaseModel):
    id: int = Field(description="脚本 ID")
    topic_id: int = Field(description="关联话题 ID")
    title: str = Field(description="标题")
    content: str = Field(description="内容")
    platform: str = Field(default="", description="平台")
    format: str = Field(default="video", description="格式 video/image/text")
    status: str = Field(default="draft", description="状态 draft/review/published")


class ContentCalendarItem(BaseModel):
    id: int = Field(description="日程 ID")
    script_id: int = Field(description="关联脚本 ID")
    platform: str = Field(description="发布平台")
    scheduled_at: str = Field(description="计划发布时间")
    status: str = Field(default="scheduled", description="状态 scheduled/published/cancelled")


class ContentTopicListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


class ContentScriptListResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


class ContentCalendarResponse(BaseModel):
    success: bool = Field(default=True)
    data: list[dict] = Field(default_factory=list)


# --- API Tags metadata for OpenAPI ---

api_tags_metadata = [
    {"name": "health", "description": "**健康检查** — 服务存活检测与状态查询。用于监控和自动化运维。"},
    {"name": "agents", "description": "**Agent 管理** — 获取所有已注册的 AI Agent 列表及其状态。Agent 是系统的核心执行单元。"},
    {"name": "comments", "description": "**评论管理** — 多平台评论的获取、AI 情感分析、批量处理与自动回复。支持 TikTok、Shopee、Amazon。"},
    {"name": "chat", "description": "**AI 对话** — 与 CrossBorder AI 助手进行自然语言对话。获取数据分析、优化建议、内容生成等。"},
    {"name": "dashboard", "description": "**数据仪表盘** — 跨域业务数据汇总、趋势图表、平台分布分析。支持实时与历史数据。"},
    {"name": "workflows", "description": "**工作流引擎** — 自动化工作流（差评处理、广告优化、库存补货）的定义、执行与历史追踪。"},
    {"name": "knowledge-base", "description": "**知识库 RAG** — 向量化知识的增删查改与语义检索。为 Agent 提供上下文增强。"},
    {"name": "observability", "description": "**可观测性** — Agent 执行追踪、延迟指标、Token 消耗统计、错误率监控。全链路可观测。"},
    {"name": "collaboration", "description": "**多 Agent 协作** — Supervisor Agent 将复杂任务分解并委派给多个专业 Agent 并行执行，聚合结果。"},
    {"name": "streaming", "description": "**流式响应 (SSE)** — 实时流式 AI 对话，支持打字机效果。适用于需要即时反馈的交互场景。"},
    {"name": "approval", "description": "**审批工作流** — Human-in-the-Loop 审批流程。高风险操作（暂停广告、退款、大额采购）需人工确认。"},
    {"name": "guardrails", "description": "**安全护栏** — 内容安全检测、敏感词过滤、风险评分。保障 Agent 输出合规。用于生产环境的最后防线。"},
    {"name": "events", "description": "**事件总线** — Agent 间的事件发布订阅机制。用于跨模块解耦通信和异步通知。"},
    {"name": "badges", "description": "**通知徽章** — 获取各类实时计数（待处理评论、低库存预警、客服工单等），用于前端导航栏红点提示。"},
    {"name": "scheduler", "description": "**定时调度器** — 管理周期性数据抓取任务（评论爬取），支持启动/停止/状态查询。"},
    {"name": "scraper", "description": "**分布式爬虫** — 多策略反反爬虫引擎。支持 Playwright、Crawl4AI、HTTP 三种策略，多平台适配。"},
    {"name": "customer-service", "description": "**客服中心** — 多语言客服会话管理、消息收发、工单系统。支持实时与异步沟通。"},
    {"name": "content-factory", "description": "**内容工厂** — 话题管理、脚本创作、发布日历。AI 辅助跨境电商内容全流程生产。"},
    {"name": "product-analysis", "description": "**产品分析** — 产品管理、趋势监控、利润计算。数据驱动的选品与定价决策。"},
    {"name": "ad-optimization", "description": "**广告优化** — 广告活动管理、效果指标追踪、否定关键词维护。AI 驱动的 ROAS 优化。"},
    {"name": "supply-chain", "description": "**供应链管理** — 库存管理、低库存预警、销售预测、采购单管理。端到端供应链可视化。"},
    {"name": "ai-generate", "description": "**AI 内容生成** — 一键生成 Product Listing 标题、五点描述、短视频脚本、多语言文案。"},
    {"name": "charts", "description": "**图表数据** — 为各模块提供统一图表数据接口。支持评论趋势、情感分布、利润分析等。"},
    {"name": "attribution", "description": "**归因分析** — 多渠道归因分析、触点路径追踪、转化事件管理。支持5种归因模型和ROI分析。"},
    {"name": "platforms", "description": "**平台适配** — 电商平台 API 统一适配层。支持 Amazon、Shopee、TikTok Shop、Lazada 四大平台的连接管理、数据同步和操作代理。"},
]