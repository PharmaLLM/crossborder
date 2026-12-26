export interface User {
  id: string;
  name: string;
  avatar?: string;
  email: string;
}

export interface Agent {
  id: string;
  name: string;
  icon: string;
  description: string;
  enabled: boolean;
  status: 'running' | 'stopped' | 'error';
  stats: AgentStats;
}

export interface AgentStats {
  totalActions: number;
  successRate: number;
  lastRun?: string;
}

export interface Comment {
  id: string;
  platform: 'tiktok' | 'shopee' | 'amazon';
  author: string;
  avatar?: string;
  content: string;
  language: string;
  sentiment: 'positive' | 'neutral' | 'negative';
  timestamp: string;
  replied: boolean;
  replyDraft?: string;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
}

export interface Toast {
  id: string;
  type: 'alert' | 'action' | 'reminder' | 'info';
  title: string;
  message: string;
  timestamp: number;
}

export interface NavItem {
  id: string;
  label: string;
  icon: string;
  badge?: number;
}

export interface DashboardMetrics {
  pendingComments: number;
  autoReplyRate: number;
  activeSessions: number;
  todaySales: number;
  adSpend: number;
  acos: number;
  roas: number;
  customerSatisfaction: number;
}

export interface CustomerSession {
  id: string;
  session_id: string;
  customer_name: string;
  email: string;
  platform: string;
  status: 'active' | 'pending' | 'closed';
  created_at: string;
  last_message_at: string;
  customer_id: string;
  order_id: string;
  market: string;
}

export interface CustomerMessage {
  id: string;
  session_id: string;
  role: 'user' | 'agent' | 'assistant';
  content: string;
  language: string;
  created_at: string;
  delivery_status: 'saved' | 'sent';
}

export interface CustomerTicket {
  id: string;
  session_id: string;
  subject: string;
  priority: 'low' | 'normal' | 'high' | 'urgent';
  status: 'open' | 'in_progress' | 'resolved';
  created_at: string;
  assigned_to: string;
  due_at?: string;
  handoff?: Record<string, unknown>;
}

export interface CustomerServiceStats {
  total_sessions: number;
  active_sessions: number;
  total_messages: number;
  avg_response_time: number | null;
  today_messages: number;
  open_tickets: number;
  total_tickets: number;
  resolved_tickets: number;
}

export interface ContentTopic {
  id: number;
  topic: string;
  platform: string;
  priority: 'low' | 'normal' | 'high';
  status: 'pending' | 'in_progress' | 'completed';
  created_at: string;
}

export interface ContentScript {
  id: number;
  topic_id: number;
  title: string;
  content: string;
  platform: string;
  format: 'video' | 'image' | 'text';
  status: 'draft' | 'review' | 'published';
  created_at: string;
}

export interface ContentCalendarEvent {
  id: number;
  script_id: number;
  platform: string;
  scheduled_at: string;
  status: 'scheduled' | 'published' | 'cancelled';
}

export interface ContentFactoryStats {
  total_topics: number;
  total_scripts: number;
  published_count: number;
  scheduled_count: number;
}

export interface Product {
  id: string;
  product_id: string;
  name: string;
  platform: string;
  price: number;
  cost: number;
  category: string;
  status: 'active' | 'monitoring' | 'paused';
  created_at: string;
  currency: string | null;
  market: string;
  gross_margin: number | null;
}

export interface ProductTrend {
  id: number;
  keyword: string;
  platform: string;
  search_volume: number | null;
  trend_direction: string;
  recorded_at: string;
}

export interface ProfitCalculation {
  revenue: number;
  cost: number;
  platform_fee: number;
  shipping_cost: number;
  net_profit: number;
  profit_margin: number;
}

export interface ProductAnalysisStats {
  total_products: number;
  monitoring_count: number;
  avg_profit_margin: number | null;
  avg_gross_margin: number | null;
  trending_count: number;
}

export interface AdCampaign {
  id: string;
  name: string;
  platform: string;
  budget: number;
  start_date: string;
  status: 'active' | 'paused' | 'completed';
  created_at: string;
  acos?: number;
  roas?: number;
}

export interface AdMetrics {
  id: number;
  campaign_id: string;
  impressions: number;
  clicks: number;
  spend: number;
  sales: number;
  acos: number;
  roas: number;
  ctr: number;
  date: string;
}

export interface NegativeKeyword {
  id: number;
  campaign_id: string;
  keyword: string;
  created_at: string;
}

export interface AdOptimizationStats {
  total_campaigns: number;
  active_campaigns: number;
  total_spend: number;
  avg_acos: number;
  avg_roas: number;
}

export interface InventoryItem {
  id: number;
  product_id: string;
  product_name: string;
  quantity: number;
  warehouse: string;
  reorder_point: number;
  status: 'in_stock' | 'low_stock' | 'out_of_stock';
  created_at: string;
}

export interface SalesForecast {
  id: number;
  product_id: string;
  predicted_sales: number;
  confidence_level: number;
  forecast_date: string;
  created_at: string;
}

export interface PurchaseOrder {
  id: string | number;
  order_id?: string;
  product_id: string;
  product_name: string;
  quantity: number;
  supplier: string;
  unit_cost: number;
  total_cost: number;
  warehouse?: string;
  received_quantity?: number;
  status: 'draft' | 'submitted' | 'confirmed' | 'in_transit' | 'partially_received' | 'received' | 'cancelled' | 'pending' | 'approved' | 'shipped';
  created_at: string;
}

export interface SupplyChainStats {
  total_inventory_items: number;
  low_stock_count: number;
  pending_orders: number;
  total_forecast_value: number;
}

export interface HookVariant {
  id?: number;
  topic: string;
  hook_text?: string;
  hook?: string;
  platform: string;
  tone: string;
  variant_index?: number;
  script_starter?: string;
  emotion_trigger?: string;
  suitable_for?: string;
  status?: string;
  created_at?: string;
}

export interface TrendKeyword {
  keyword: string;
  platform: string;
  search_volume: number;
  trend_direction: string;
  recorded_at: string;
}

export interface HookStats {
  total_hooks: number;
  draft_hooks: number;
  selected_hooks: number;
}

export interface ApprovalItem {
  id: string;
  agent: string;
  action_type: string;
  description: string;
  risk_level: 'low' | 'medium' | 'high' | 'critical';
  created_at: number;
  status: 'pending' | 'approved' | 'rejected' | 'timeout' | 'auto_approved';
  params?: Record<string, unknown>;
  resolved_at?: number;
  resolved_by?: string;
  resolution_note?: string;
  execution?: ActionResult | null;
}

export interface ActionResult {
  ok: boolean;
  kind?: string;
  status?: string;
  executed?: boolean;
  message?: string;
  error?: string;
  result?: unknown;
  approval_id?: string;
  approval?: ApprovalItem;
  request_key?: string;
}

export interface CollaborationSession {
  session_id: string;
  summary: string;
  subtask_results: SubTaskResult[];
  blackboard_snapshot: Record<string, unknown>;
  duration_ms: number;
  replan_history: ReplanEntry[];
}

export interface SubTaskResult {
  id: string;
  agent: string;
  description: string;
  status: 'completed' | 'failed' | 'pending' | 'skipped';
  result: Record<string, unknown>;
  error: string;
  expected_outcome: string;
  replan_count: number;
}

export interface ReplanEntry {
  trigger_batch: number;
  reason: string;
  failed_tasks: string[];
  unexpected_tasks: string[];
  replan_attempt: number;
}

export interface EventLog {
  id: number;
  event_type: string;
  source: string;
  data: Record<string, unknown>;
  timestamp: number;
}

export interface ObservabilityMetrics {
  total_requests: number;
  total_errors: number;
  total_tool_calls: number;
  total_llm_tokens: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  error_rate: number;
  uptime_seconds: number;
}

export interface AgentTrace {
  trace_id: string;
  agent_name: string;
  intent: string;
  user_input: string;
  response: string;
  latency_ms: number;
  tool_calls: Record<string, unknown>[];
  error: string;
}

export interface AgentStat {
  name: string;
  count: number;
  errors: number;
  avg_latency_ms: number;
}

export interface KnowledgeDoc {
  id: number;
  title: string;
  content: string;
  category: string;
  tags: string[];
  created_at: string;
}

export interface GuardStats {
  total_checks: number;
  blocks: number;
  pass_rate: number;
}

export interface KnowledgeBaseStats {
  total: number;
  documents: KnowledgeDoc[];
}

export interface CompetitorPrice {
  product_name: string;
  platform: string;
  competitors: Array<{ name: string; price: number; rating: number; reviews: number }>;
  market_avg_price: number;
  price_position: string;
}

export interface PricingSuggestion {
  product_name: string;
  platform: string;
  suggested_price: number;
  current_price?: number;
  price_range: { min: number; max: number };
  reasoning: string;
  profit_margin: number;
}

export interface CrossBorderPrice {
  product_name: string;
  base_price: number;
  target_market: string;
  platform_fee: number;
  tariff: number;
  vat: number;
  shipping: number;
  total_cost: number;
  suggested_price: number;
}

export interface OrderInfo {
  order_id: string;
  platform: string;
  status: string;
  tracking_number?: string;
  carrier?: string;
  estimated_delivery?: string;
  events?: Array<{ time: string; event: string; location: string }>;
}

export interface OrderDetail {
  order_id: string;
  platform: string;
  order_date: string;
  items: Array<{ sku: string; name: string; qty: number; price: number }>;
  total: number;
  currency: string;
  fulfillment_status: string;
  [key: string]: unknown;
}

export interface ComplianceResult {
  product_name: string;
  target_market: string;
  applicable_regulations: Record<string, string>;
  compliance_status: string;
  risk_level: string;
  required_certifications: string[];
}

export interface TaxCompliance {
  product_name: string;
  target_market: string;
  applicable_vat_rate: number;
  estimated_tax: number;
  total_with_tax: number;
  registration_required: boolean;
}

export interface SentimentAnalysis {
  product_id: string;
  dimensions: Record<string, { score: number; label: string }>;
  overall_score: number;
  overall_label: string;
}

export interface ReviewKeywords {
  product_id: string;
  keywords: Array<{ word: string; frequency: number; category: string }>;
}

export interface CustomerSegment {
  segment?: string;
  count?: number;
  avg_clv?: number;
  churn_risk?: number;
  description?: string;
  [key: string]: unknown;
}

export interface ChurnPrediction {
  platform: string;
  at_risk_count: number;
  high_risk: Array<{ customer_id: string; churn_probability: number; last_order_days: number }>;
}

export interface AfterSalesIssue {
  order_id: string;
  issue_type: string;
  severity: string;
  auto_resolvable: boolean;
  recommended_action: string;
}

export interface RefundPlan {
  order_id: string;
  refund_type: string;
  refund_amount: number;
  refund_method: string;
  processing_time: string;
}

export interface SEOKeyword {
  keyword: string;
  search_volume: number;
  competition: number;
  relevancy: number;
  commercial_intent: string;
}

export interface ListingOptimization {
  product_name: string;
  platform: string;
  current_score: number;
  optimized_score: number;
  suggestions: Array<{ field: string; current: string; suggested: string; impact: string }>;
}

export interface ABTestExperiment {
  id: number;
  name: string;
  test_type: string;
  status: string;
  variants: Array<{
    variant_name: string;
    content: string;
    impressions: number;
    conversions: number;
    conversion_rate: number;
  }>;
  winner?: string;
  confidence?: number;
}

export interface SocialAccount {
  id: number;
  platform: string;
  account_name: string;
  enabled: boolean;
  last_published_at?: string;
}

export interface SocialPost {
  id: number;
  account_id: number;
  content_type: string;
  title?: string;
  body: string;
  status: string;
  scheduled_at?: string;
  published_at?: string;
}

export interface PipelineJob {
  id: number;
  job_name: string;
  job_type: string;
  source: string;
  status: string;
  last_run_at?: number;
  last_run_status?: string;
  enabled: boolean;
}

export interface AuditLog {
  id: number;
  action: string;
  resource_type: string;
  resource_id?: string;
  user_id?: string;
  severity?: string;
  category?: string;
  timestamp: string | number;
  agent?: string;
  risk_level?: 'low' | 'medium' | 'high' | 'critical';
  details?: Record<string, unknown>;
  hash?: string;
  verified?: boolean;
  [key: string]: unknown;
}

export interface Tenant {
  id: string;
  name: string;
  plan: 'free' | 'starter' | 'pro' | 'enterprise' | string;
  status?: string;
  owner_user_id?: string;
  member_count?: number;
  created_at?: string;
  is_active?: boolean;
  quotas?: Record<string, number>;
  usage?: Record<string, number>;
  [key: string]: unknown;
}

export interface DashboardWidget {
  id: string;
  type: string;
  title: string;
  position: { x: number; y: number; w: number; h: number };
  config: Record<string, unknown>;
}

export interface BatchOperation {
  id: number;
  operation_type: string;
  target_type: string;
  status: string;
  total_items: number;
  processed_items: number;
  failed_items: number;
}

export interface KnowledgeSource {
  id: number;
  source_type: string;
  name: string;
  enabled: boolean;
  last_ingested_at?: number;
  ingest_count: number;
}

// ===== Agent 反馈类型 (N1 Continuous Learning) =====

export type FeedbackType = 'thumbs_up' | 'thumbs_down' | 'adopted' | 'rejected' | 'data_incorrect' | 'not_applicable' | 'execution_failed' | 'outcome_poor';

export interface AgentFeedback {
  session_id: string;
  user_id: string;
  agent_name: string;
  intent: string;
  user_input: string;
  agent_summary: string;
  feedback_type: FeedbackType;
  comment: string;
}

export interface FeedbackStats {
  agent_name: string;
  thumbs_up: number;
  thumbs_down: number;
  adopted: number;
  rejected: number;
  total: number;
  satisfaction_rate: number;
}

// ===== Ontology 类型 (N2 Palantir Ontology) =====

export interface OntologySchema {
  object_types: Record<string, ObjectTypeDef>;
  link_types: Record<string, LinkTypeDef>;
  action_types: Record<string, ActionTypeDef>;
}

export interface ObjectTypeDef {
  display_name: string;
  table: string;
  primary_key: string;
  description: string;
  properties: Record<string, { type: string; description: string }>;
}

export interface LinkTypeDef {
  display_name: string;
  source_type: string;
  target_type: string;
  cardinality: string;
  description: string;
}

export interface ActionTypeDef {
  display_name: string;
  target_type: string;
  parameters: Record<string, { type: string; required: boolean }>;
  description: string;
}

export interface GraphData {
  entity: { type: string; id: string; properties: Record<string, unknown> };
  neighbors: NeighborGroup[];
  summary: string;
}

export interface NeighborGroup {
  link_name: string;
  direction: string;
  target_type: string;
  items: Record<string, unknown>[];
}

export interface OntologyStats {
  object_type_count: number;
  link_type_count: number;
  action_type_count: number;
  dynamic_relation_count: number;
}

// ===== Prometheus 指标类型 (P3 可观测性升级) =====

export interface PrometheusMetrics {
  llm_calls: {
    total: number;
    by_agent: Record<string, number>;
    by_status: Record<string, number>;
  };
  tool_calls: {
    total: number;
    by_tool: Record<string, number>;
    error_rate: number;
  };
  agent_executions: {
    total: number;
    by_agent: Record<string, { count: number; avg_duration_s: number }>;
  };
  supervisor: {
    subtasks_total: number;
    replans_total: number;
    replan_attempts: number;
  };
  http: {
    requests_total: number;
    in_progress: number;
    error_rate: number;
  };
  llm_latency: {
    p50_ms: number;
    p95_ms: number;
    p99_ms: number;
    buckets: Array<{ le: string; count: number }>;
  };
}

// ===== F8: Continuous Learning 闭环 - 反馈洞察 =====

export interface FeedbackInsight {
  agent_name: string;
  analysis_period_days: number;
  total_feedback: number;
  thumbs_up: number;
  thumbs_down: number;
  adopted: number;
  rejected: number;
  strengths: string[];
  weaknesses: string[];
  suggestions: string[];
}

// ===== F10: Audit 日志 (已与上方 AuditLog 合并,此处补充 F10 专用字段) =====
// 注意: AuditLog 已在上方声明,TypeScript declaration merging 会自动合并。
// 此处不再重复声明,以下字段已在上方 AuditLog 中通过 [key: string]: unknown 覆盖。

export interface ComplianceReport {
  period_days: number;
  total_operations: number;
  critical_events: number;
  high_risk_operations: number;
  compliance_score: number;
  violations: Array<{ type: string; count: number; severity: string }>;
  generated_at: string;
}

// ===== F11: Tenant 多租户管理 (Tenant 已与上方合并,此处仅保留补充类型) =====

export interface TenantMember {
  user_id: string;
  role: 'owner' | 'admin' | 'member' | 'viewer';
  joined_at: string;
}

export interface TenantUsage {
  api_calls_month: number;
  api_calls_limit: number;
  storage_mb: number;
  storage_limit_mb: number;
  agent_executions_month: number;
  agent_executions_limit: number;
}

// ===== F15: Memory 浏览器 =====

export interface MemoryStats {
  working_memory_messages: number;
  episodic_memory_count: number;
  episodic_vec_count: number;
  user_profile_count: number;
  entity_memory_count: number;
  procedural_memory_count: number;
  session_handoff_count: number;
}

export interface EpisodicMemoryEntry {
  id: number;
  user_id: string;
  session_id: string;
  query: string;
  response_summary: string;
  intent: string;
  created_at: number;
  /** F15: 后端格式化后的时间字符串(列表接口附加) */
  created_at_fmt?: string;
  /** F15: 后端旧字段名兼容(response / response_summary) */
  response?: string;
  [key: string]: unknown;
}

export interface UserProfile {
  user_id: string;
  frequent_intents: string[];
  preferences: Record<string, unknown>;
  last_active: number;
}

export interface ProceduralApproach {
  id: number;
  agent_name: string;
  task_type: string;
  approach: string;
  success: boolean;
  result: string;
  created_at: number;
  /** F15: 后端列表接口附加字段 */
  result_summary?: string;
  created_at_fmt?: string;
  [key: string]: unknown;
}

/** F15: 实体记忆条目(后端字段动态,带 index signature) */
export interface EntityMemoryEntry {
  user_id?: string;
  entity_type?: string;
  entity_id?: string;
  entity_name?: string;
  summary?: string;
  created_at?: number;
  created_at_fmt?: string;
  [key: string]: unknown;
}

/** F15: 会话交接记录(后端字段动态,带 index signature) */
export interface SessionHandoffEntry {
  user_id?: string;
  from_session?: string;
  to_session?: string;
  summary?: string;
  decisions?: string[] | string;
  pending_tasks?: string[] | string;
  created_at?: number;
  created_at_fmt?: string;
  [key: string]: unknown;
}

/** F15: 用户画像详情(后端 user_profiles 表动态字段) */
export interface UserProfileDetail {
  user_id?: string;
  interaction_count?: number;
  total_sessions?: number;
  avg_session_length?: number;
  language?: string;
  budget_range?: string;
  preferred_platforms?: string[] | string;
  categories?: string[] | string;
  frequent_intents?: string[] | string;
  last_interaction_at?: string;
  [key: string]: unknown;
}

// ===== F16: LLM Pool 状态 =====

export interface LLMPoolStatus {
  max_workers: number;
  active_threads: number;
  idle_threads: number;
  pending_tasks: number;
  utilization: number;
  thread_name_prefix: string;
  is_initialized: boolean;
}

// ===== F12: 评论洞察数据结构 =====

/** CommentInsightPage 评论项(扩展 Comment 增加 keywords 字段) */
export interface CommentInsightItem extends Comment {
  keywords?: string[];
}

/** 情感分析结果(后端字段名可能为 positive 或 positive_count) */
export interface SentimentData {
  positive?: number;
  positive_count?: number;
  neutral?: number;
  neutral_count?: number;
  negative?: number;
  negative_count?: number;
  summary?: string;
  [key: string]: unknown;
}

/** 关键词提取结果项 */
export interface KeywordItem {
  keyword?: string;
  word?: string;
  name?: string;
  count?: number;
  frequency?: number;
  score?: number;
  sentiment?: string;
  category?: string;
}

/** 关键词数据(可能直接是数组,也可能含 keywords/items 字段) */
export interface KeywordsData {
  keywords?: KeywordItem[];
  items?: KeywordItem[];
  [key: string]: unknown;
}

/** 趋势项 */
export interface TrendItem {
  trend?: string;
  topic?: string;
  name?: string;
  change?: number;
  description?: string;
}

/** 趋势数据 */
export interface TrendsData {
  keywords?: TrendItem[];
  items?: TrendItem[];
  [key: string]: unknown;
}

/** 综合报告项 */
export interface ReportItem {
  text?: string;
  action?: string;
}

/** 综合报告数据 */
export interface ReportData {
  title?: string;
  summary?: string;
  recommendations?: Array<string | ReportItem>;
  [key: string]: unknown;
}

/** 评论洞察 API 响应联合类型 */
export type CommentInsightResult = SentimentData | KeywordsData | TrendsData | ReportData | KeywordItem[] | TrendItem[];

// ===== F12: 跨平台数据结构 =====

export interface PlatformProduct {
  sku: string;
  title: string;
  price: number;
  platform: string;
  stock?: number;
  [key: string]: unknown;
}

export interface PlatformOrder {
  order_id: string;
  status: string;
  total: number;
  items?: number;
  created_at?: string;
  [key: string]: unknown;
}

export interface PlatformInventory {
  sku: string;
  quantity: number;
  warehouse?: string;
  [key: string]: unknown;
}

export interface PlatformReview {
  review_id: string;
  rating: number;
  content: string;
  author?: string;
  [key: string]: unknown;
}

// ===== F12: 客户情报数据结构 =====

export interface CustomerProfile {
  user_id: string;
  segment?: string;
  lifetime_value?: number;
  frequent_intents?: string[];
  preferences?: Record<string, unknown>;
  last_active?: number;
  [key: string]: unknown;
}

// ===== F12: 定价建议数据结构 =====

export interface PricingStrategy {
  strategy: string;
  suggested_price?: number;
  reason?: string;
  confidence?: number;
  [key: string]: unknown;
}

export interface PriceSuggestion {
  sku: string;
  current_price: number;
  suggested_price: number;
  competitor_price?: number;
  strategies?: PricingStrategy[];
  [key: string]: unknown;
}

// ===== F12: 竞品监控数据结构 =====

export interface Competitor {
  id: string;
  name: string;
  platform?: string;
  price?: number;
  rating?: number;
  [key: string]: unknown;
}

export interface CompetitorPriceChange {
  competitor_id: string;
  product_sku: string;
  old_price: number;
  new_price: number;
  change_percent: number;
  timestamp: string;
  [key: string]: unknown;
}

// ===== F12: SEO 建议数据结构 =====

export interface SEOKeywordSuggestion {
  keyword: string;
  search_volume?: number;
  difficulty?: number;
  opportunity?: number;
  [key: string]: unknown;
}

export interface SEOReport {
  title?: string;
  summary?: string;
  keywords?: SEOKeywordSuggestion[];
  recommendations?: Array<string | { text?: string; action?: string }>;
  [key: string]: unknown;
}

// ===== F12: 仪表盘卡片数据 =====

export interface DashboardCardData {
  title: string;
  value: number | string;
  trend?: number;
  unit?: string;
  [key: string]: unknown;
}

// ===== F12: 社交发布性能数据 =====

export interface SocialPerformance {
  total_posts: number;
  total_reach: number;
  total_engagement: number;
  by_platform: Record<string, unknown>;
  [key: string]: unknown;
}

// ===== F12: 客户智能数据结构 =====

export interface ChurnRiskItem {
  customer_id?: string;
  name?: string;
  customer_name?: string;
  churn_probability?: number;
  churn_risk?: number;
  last_order_days?: number;
  [key: string]: unknown;
}

export interface ChurnData {
  high_risk?: number | ChurnRiskItem[];
  high_risk_count?: number;
  medium_risk?: number;
  medium_risk_count?: number;
  low_risk?: number;
  low_risk_count?: number;
  avg_churn_probability?: number;
  [key: string]: unknown;
}

export interface CLVSegment {
  name?: string;
  segment?: string;
  clv?: number;
  value?: number;
  [key: string]: unknown;
}

export interface CLVData {
  avg_clv?: number;
  average_clv?: number;
  max_clv?: number;
  highest_clv?: number;
  min_clv?: number;
  lowest_clv?: number;
  segments?: CLVSegment[];
  [key: string]: unknown;
}

export interface RetentionStrategy {
  strategy?: string;
  name?: string;
  action?: string;
  description?: string;
  target_segment?: string;
  [key: string]: unknown;
}

export interface SegmentData {
  segments?: CustomerSegment[];
  customers?: CustomerSegment[];
  items?: CustomerSegment[];
  [key: string]: unknown;
}

export interface RetentionData {
  strategies?: RetentionStrategy[];
  items?: RetentionStrategy[];
  [key: string]: unknown;
}

// ===== F12: 定价顾问扩展类型 =====

/** 产品含竞品均价等扩展字段 */
export interface ProductWithMetrics extends Product {
  competitor_avg?: number;
  market_avg_price?: number;
  product_name?: string;
  [key: string]: unknown;
}

/** 定价建议响应(后端字段动态) */
export interface PricingSuggestionResult {
  suggested_price?: number;
  price?: number;
  price_range?: string;
  min_price?: number;
  max_price?: number;
  estimated_margin?: number;
  profit_margin?: number;
  reason?: string;
  [key: string]: unknown;
}

/** 促销模拟响应 */
export interface PricingSimulation {
  discounted_price?: number;
  final_price?: number;
  sales_change?: number | string;
  volume_change?: number | string;
  estimated_profit?: number;
  profit?: number;
  risk?: string;
  [key: string]: unknown;
}

/** 跨境定价响应 */
export interface CrossBorderPriceResult {
  target_price?: number;
  local_price?: number;
  tariff?: number;
  customs_duty?: number;
  shipping_cost?: number;
  exchange_rate?: number | string;
  profit_margin?: number;
  [key: string]: unknown;
}

// ===== F12: 订单管理扩展类型 =====

export interface OrderListItem {
  order_id?: string;
  id?: string;
  platform?: string;
  status?: string;
  fulfillment_status?: string;
  total?: number;
  total_price?: number;
  order_date?: string;
  created_at?: string;
  customer?: string;
  customer_name?: string;
  shipping_address?: string;
  items_count?: number;
  abnormal?: boolean;
  [key: string]: unknown;
}

export interface OrderTimelineEvent {
  time?: string;
  timestamp?: string;
  event?: string;
  description?: string;
  location?: string;
  [key: string]: unknown;
}

export interface OrderTrackingData {
  order_id?: string;
  tracking_number?: string;
  carrier?: string;
  estimated_delivery?: string;
  events?: OrderTimelineEvent[];
  timeline?: OrderTimelineEvent[];
  [key: string]: unknown;
}

// ===== F12: 竞品监控扩展类型 =====

export interface CompetitorProduct {
  id?: string;
  sku?: string;
  name?: string;
  product_name?: string;
  platform?: string;
  price?: number;
  current_price?: number;
  our_price?: number;
  rating?: number;
  change?: number;
  change_percent?: number;
  listing_url?: string;
  in_stock?: boolean;
  [key: string]: unknown;
}

export interface CompetitorPriceData {
  price_changes?: number;
  products?: CompetitorProduct[];
  items?: CompetitorProduct[];
  [key: string]: unknown;
}

export interface CompetitorReviewData {
  reviews?: Array<Record<string, unknown>>;
  items?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export interface CompetitorListingData {
  listings?: Array<Record<string, unknown>>;
  items?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

// F12: AfterSales 售后服务类型
export interface ClassifyIssueData {
  category?: string;
  type?: string;
  severity?: string;
  priority?: string;
  description?: string;
  [key: string]: unknown;
}

export interface RefundPlanData {
  amount?: number;
  refund_amount?: number;
  method?: string;
  refund_method?: string;
  processing_time?: string;
  eta?: string;
  note?: string;
  [key: string]: unknown;
}

export interface ReturnLabelData {
  return_address?: string;
  address?: string;
  carrier?: string;
  shipping_carrier?: string;
  tracking_number?: string;
  tracking?: string;
  label_url?: string;
  [key: string]: unknown;
}

export interface CompensationData {
  type?: string;
  compensation_type?: string;
  value?: number;
  amount?: number;
  reason?: string;
  [key: string]: unknown;
}

// F12: Compliance 合规检查类型
export interface ComplianceItem {
  name?: string;
  requirement?: string;
  rule?: string;
  description?: string;
  status?: string;
  compliance_level?: string;
  level?: string;
  [key: string]: unknown;
}

export interface ComplianceData {
  items?: ComplianceItem[];
  checks?: ComplianceItem[];
  requirements?: ComplianceItem[];
  summary?: string;
  certifications_required?: number;
  [key: string]: unknown;
}

// F12: Rules 规则类型
export interface RuleKeyFactor {
  factor?: string;
  weight?: number;
  description?: string;
  [key: string]: unknown;
}

export interface ShippingOption {
  name?: string;
  days?: number | string;
  free_threshold?: string | number;
  surcharge?: string | number;
  [key: string]: unknown;
}

// ============================================================
// v2.1.0 新增类型(Skill Market + Benchmark + Agentic Landing Page)
// ============================================================

// M1: Skill Market
export interface SkillMarketEntry {
  skill_id: string;
  name: string;
  description: string;
  category?: string;
  tags: string[];
  creator: string;
  version: string;
  source: 'builtin' | 'market' | 'cloned';
  skill_yaml: string;
  skill_body: string;
  references_json?: Record<string, string>;
  status?: 'published' | 'draft';
  usage_count: number;
  success_count?: number;
  failure_count?: number;
  success_rate: number;
  avg_rating: number;
  rating_count: number;
  cloned_from?: string;
  created_at: number;
  updated_at: number;
}

export interface SkillMarketStats {
  total: number;
  by_category: Array<{ category: string | null; cnt: number }>;
  by_source: Array<{ source: string; cnt: number }>;
  top_used: Array<{ name: string; usage_count: number; success_rate: number; avg_rating: number }>;
}

// M2: Benchmark
export interface IndustryBenchmark {
  id: number;
  category_l3: string;
  region: string;
  time_bucket: string;
  metric_name: string;
  p25: number | null;
  p50: number | null;
  p75: number | null;
  p90: number | null;
  sample_size: number;
  source: string;
  updated_at: number;
}

export interface BenchmarkComparison {
  value: number;
  p25: number | null;
  p50: number | null;
  p75: number | null;
  p90: number | null;
  percentile_rank: number | null;
  verdict: string;
  sample_size: number;
}

// M3: Agentic Landing Page
export interface AgenticLandingPage {
  landing_id: string;
  product_id: string;
  structured_jsonld: string;
  natural_language_tags: string[];
  image_descriptions: Array<{ url?: string; desc: string; objects?: string[] }>;
  target_audience?: string;
  primary_selling_points: string[];
  secondary_selling_points?: string[];
  usage_scenarios?: string[];
  faqs?: Array<{ question: string; answer: string }>;
  version: number;
  generated_by: string;
  generated_at: number;
  updated_at: number;
}
