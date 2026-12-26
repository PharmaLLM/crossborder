import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';
import type {
  Agent,
  Comment,
  DashboardMetrics,
  AgentFeedback,
  FeedbackStats,
  OntologySchema,
  GraphData,
  OntologyStats,
  PrometheusMetrics,
  MemoryStats,
  EpisodicMemoryEntry,
  UserProfileDetail,
  EntityMemoryEntry,
  ProceduralApproach,
  SessionHandoffEntry,
  LLMPoolStatus,
  // v2.1.0 新增类型(P2 阶段仅 Skill Market;P4/P6 阶段会启用其他类型)
  SkillMarketEntry,
  SkillMarketStats,
  IndustryBenchmark,
  BenchmarkComparison,
  AgenticLandingPage,
} from '../types';
import { API_TIMEOUT_MS, API_LONG_TIMEOUT_MS } from '../config/constants';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api',
  timeout: API_TIMEOUT_MS,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem('auth_token');
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    if (axios.isCancel(error)) return Promise.reject(error);
    const status = error.response?.status;
    const detail = (error.response?.data as { detail?: unknown })?.detail;
    const message = typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : error.message || '请求失败';

    if (status === 401) {
      localStorage.removeItem('auth_token');
      // 不跳转到不存在的 /login，改为派发事件让 UI 层处理（如显示登录提示）
      window.dispatchEvent(new CustomEvent('auth:expired'));
      return Promise.reject(error);
    }

    if (status && status >= 500) {
      const config = error.config as (InternalAxiosRequestConfig & { _retried?: number }) | undefined;
      if (config && ['get', 'head', 'options'].includes(config.method || 'get') && (config._retried || 0) < 2) {
        config._retried = (config._retried || 0) + 1;
        // 指数退避：500ms、1000ms
        await new Promise((r) => setTimeout(r, 500 * config._retried!));
        return api.request(config);
      }
      // F7: 重试耗尽后派发统一错误事件,由 App 层显示 toast
      window.dispatchEvent(new CustomEvent('api:error', { detail: message }));
    } else if (!status) {
      // F7: 网络错误(无响应)也派发统一错误事件
      window.dispatchEvent(new CustomEvent('api:error', { detail: message }));
    }

    console.error(`API Error: ${message}`);
    return Promise.reject(error);
  }
);

export const healthAPI = {
  check: () => api.get('/health').then((r) => r.data),
};

export const agentsAPI = {
  getAll: () => api.get<Agent[]>('/agents').then((r) => r.data),
};

export const commentsAPI = {
  getAll: (platform = 'all', sentiment = 'all') =>
    api.get<Comment[]>('/comments', { params: { platform, sentiment } }).then((r) => r.data),
  analyze: (data: { id: string; platform: string; content: string; language: string }) =>
    api.post('/comments/analyze', data).then((r) => r.data),
  batchAnalyze: (data: Array<{ id: string; platform: string; content: string; language: string }>) =>
    api.post('/comments/batch-analyze', data).then((r) => r.data),
  reply: (id: string, reply?: string) =>
    api.post(`/comments/${id}/reply`, { reply }).then((r) => r.data),
  getSentimentChart: () =>
    api.get('/comments/sentiment-chart').then((r) => r.data),
};

export const chatAPI = {
  send: (content: string, agentContext?: string) =>
    api.post('/chat', { content, agent_context: agentContext }).then((r) => r.data),
  getHistory: (sessionId = 'default', limit = 20) =>
    api.get('/chat/history', { params: { session_id: sessionId, limit } }).then((r) => r.data),
};

export const dashboardAPI = {
  getMetrics: () => api.get<DashboardMetrics>('/dashboard/metrics').then((r) => r.data),
  getTrends: () => api.get('/dashboard/trends').then((r) => r.data),
  getPlatformDistribution: () => api.get('/dashboard/platform-distribution').then((r) => r.data),
};

export const knowledgeBaseAPI = {
  getAll: () => api.get('/knowledge-base').then((r) => r.data),
  add: (title: string, content: string, category = 'general', tags: string[] = []) =>
    api.post('/knowledge-base', { title, content, category, tags }).then((r) => r.data),
  search: (q: string, topK = 5, mode?: 'hybrid' | 'vector' | 'bm25') =>
    api.get('/knowledge-base/search', { params: { q, top_k: topK, mode } }).then((r) => r.data),
  delete: (docId: number) =>
    api.delete(`/knowledge-base/${docId}`).then((r) => r.data),
};

export const customerServiceAPI = {
  getSessions: (status = 'all', limit = 50) =>
    api.get('/customer-service/sessions', { params: { status, limit } }).then((r) => r.data),
  getMessages: (sessionId: string) =>
    api.get(`/customer-service/sessions/${sessionId}/messages`).then((r) => r.data),
  createSession: (name: string, email = '', platform = '') =>
    api.post('/customer-service/sessions', null, { params: { name, email, platform } }).then((r) => r.data),
  addMessage: (sessionId: string, role: string, content: string, language = 'en', sourceRunId?: string, idempotencyKey?: string) =>
    api.post(`/customer-service/sessions/${sessionId}/message`, { role, content, language, source_run_id: sourceRunId, idempotency_key: idempotencyKey }).then((r) => r.data),
  getTickets: () =>
    api.get('/customer-service/tickets').then((r) => r.data),
  createTicket: (sessionId: string, subject: string, priority = 'normal') =>
    api.post('/customer-service/tickets', null, { params: { session_id: sessionId, subject, priority } }).then((r) => r.data),
  getStats: () =>
    api.get('/customer-service/stats').then((r) => r.data),
};

export const workflowsAPI = {
  getList: () => api.get('/workflows').then((r) => r.data),
  execute: (id: string) => api.post(`/workflows/${id}/execute`).then((r) => r.data),
  getDefinitions: () => api.get('/workflows/definitions').then((r) => r.data),
  getExecutions: () => api.get('/workflows/executions').then((r) => r.data),
  approveStep: (executionId: string, stepId: string, approved: boolean, comment = '') =>
    api.post(`/workflows/executions/${executionId}/approve`, { step_id: stepId, approved, comment }).then((r) => r.data),
  resumeWorkflow: (executionId: string) =>
    api.post(`/workflows/executions/${executionId}/resume`).then((r) => r.data),
};

export const contentFactoryAPI = {
  getTopics: (status = 'all', limit = 50) =>
    api.get('/content-factory/topics', { params: { status, limit } }).then((r) => r.data),
  addTopic: (topic: string, platform = '', priority = 'normal') =>
    api.post('/content-factory/topics', null, { params: { topic, platform, priority } }).then((r) => r.data),
  getScripts: (status = 'all', limit = 50) =>
    api.get('/content-factory/scripts', { params: { status, limit } }).then((r) => r.data),
  addScript: (topicId: number, title: string, content: string, platform = '', format = 'video') =>
    api.post('/content-factory/scripts', null, { params: { topicId, title, content, platform, format } }).then((r) => r.data),
  getCalendar: (limit = 30) =>
    api.get('/content-factory/calendar', { params: { limit } }).then((r) => r.data),
  addCalendarEvent: (scriptId: number, platform: string, scheduledAt: string) =>
    api.post('/content-factory/calendar', null, { params: { scriptId, platform, scheduledAt } }).then((r) => r.data),
  getStats: () =>
    api.get('/content-factory/stats').then((r) => r.data),
};

export const hookGeneratorAPI = {
  generate: (topic: string, platform = 'tiktok', tone = 'professional', numVariants = 5, useTrendContext = true) =>
    api.post('/content-factory/hooks/generate', { topic, platform, tone, num_variants: numVariants, use_trend_context: useTrendContext }).then((r) => r.data),
  getHooks: (topic = '', platform = '', tone = '', limit = 50) =>
    api.get('/content-factory/hooks', { params: { topic, platform, tone, limit } }).then((r) => r.data),
  saveHook: (topic: string, hookText: string, platform = '', tone = 'professional', scriptStarter = '') =>
    api.post('/content-factory/hooks', { topic, hook_text: hookText, platform, tone, script_starter: scriptStarter }).then((r) => r.data),
  updateStatus: (hookId: number, status: string) =>
    api.put(`/content-factory/hooks/${hookId}/status`, null, { params: { status } }).then((r) => r.data),
  deleteHook: (hookId: number) =>
    api.delete(`/content-factory/hooks/${hookId}`).then((r) => r.data),
  getStats: () =>
    api.get('/content-factory/hooks/stats').then((r) => r.data),
  getTrends: (platform = '', limit = 20) =>
    api.get('/content-factory/trends', { params: { platform, limit } }).then((r) => r.data),
  generateScriptStarter: (hook: string, platform = 'tiktok', tone = 'professional', topic = '') =>
    api.post('/content-factory/hooks/script-starter', null, { params: { hook, platform, tone, topic } }).then((r) => r.data),
  generateABTest: (hook: string, platform = 'tiktok', tone = 'professional', numVariants = 3) =>
    api.post('/content-factory/hooks/ab-test', { hook, platform, tone, num_variants: numVariants }).then((r) => r.data),
};

export const productAnalysisAPI = {
  getProducts: (limit = 50) =>
    api.get('/product-analysis/products', { params: { limit } }).then((r) => r.data),
  addProduct: (name: string, platform = '', price = 0, cost = 0, category = '', currency?: string) =>
    api.post('/product-analysis/products', null, { params: { name, platform, price, cost, category, currency } }).then((r) => r.data),
  getTrends: (platform = '', limit = 50) =>
    api.get('/product-analysis/trends', { params: { platform, limit } }).then((r) => r.data),
  calculateProfit: (productId: string, revenue: number, cost: number, platformFee = 0, shippingCost = 0) =>
    api.post('/product-analysis/profit', null, { params: { product_id: productId, revenue, cost, platform_fee: platformFee, shipping_cost: shippingCost } }).then((r) => r.data),
  getStats: () =>
    api.get('/product-analysis/stats').then((r) => r.data),
};

export const adOptimizationAPI = {
  getCampaigns: (status = 'all', limit = 50) =>
    api.get('/ad-optimization/campaigns', { params: { status, limit } }).then((r) => r.data),
  createCampaign: (name: string, platform = '', budget = 0, startDate = '') =>
    api.post('/ad-optimization/campaigns', null, { params: { name, platform, budget, startDate } }).then((r) => r.data),
  getMetrics: (campaignId: string, limit = 30) =>
    api.get(`/ad-optimization/campaigns/${campaignId}/metrics`, { params: { limit } }).then((r) => r.data),
  addNegativeKeyword: (campaignId: string, keyword: string) =>
    api.post('/ad-optimization/negative-keywords', null, { params: { campaignId, keyword } }).then((r) => r.data),
  getStats: () =>
    api.get('/ad-optimization/stats').then((r) => r.data),
};

export const supplyChainAPI = {
  getInventory: (limit = 50) =>
    api.get('/supply-chain/inventory', { params: { limit } }).then((r) => r.data),
  getLowStockAlerts: () =>
    api.get('/supply-chain/inventory/alerts').then((r) => r.data),
  addInventory: (productId: string, productName: string, quantity: number, warehouse = '', reorderPoint = 10) =>
    api.post('/supply-chain/inventory', null, { params: { productId, productName, quantity, warehouse, reorderPoint } }).then((r) => r.data),
  getForecasts: (productId = '', limit = 30) =>
    api.get('/supply-chain/forecasts', { params: { productId, limit } }).then((r) => r.data),
  createPurchaseOrder: (productId: string, productName: string, quantity: number, supplier = '', unitCost = 0, warehouse = '') =>
    api.post('/supply-chain/purchase-orders', null, { params: { productId, productName, quantity, supplier, unitCost, warehouse } }).then((r) => r.data),
  getPurchaseOrders: (status = 'all', limit = 50) =>
    api.get('/supply-chain/purchase-orders', { params: { status, limit } }).then((r) => r.data),
  getStats: () =>
    api.get('/supply-chain/stats').then((r) => {
      const d = r.data || {};
      return {
        total_inventory_items: Number(d.total_inventory_items ?? d.totalInventoryItems ?? 0),
        low_stock_count: Number(d.low_stock_count ?? d.lowStockItems ?? 0),
        pending_orders: Number(d.pending_orders ?? d.pendingOrders ?? 0),
        total_forecast_value: Number(d.total_forecast_value ?? d.totalForecastValue ?? 0),
        total_suppliers: Number(d.total_suppliers ?? d.totalSuppliers ?? 0),
      };
    }),
  transitionPurchaseOrder: (orderId: string, status: string, cancelReason = '') =>
    api.post(`/supply-chain/purchase-orders/${encodeURIComponent(orderId)}/transition`, null, { params: { status, cancel_reason: cancelReason } }).then((r) => r.data),
  receivePurchaseOrder: (orderId: string, receivedQuantity: number, warehouse?: string) =>
    api.post(`/supply-chain/purchase-orders/${encodeURIComponent(orderId)}/receive`, null, { params: { received_quantity: receivedQuantity, warehouse } }).then((r) => r.data),
};

export const operationsTasksAPI = {
  list: (status = 'active', assignee = '') =>
    api.get('/operations/tasks', { params: { status, assignee } }).then((r) => r.data),
  update: (id: number, payload: { status?: string; assignee?: string; note?: string; due_at?: string; resolution?: string }) =>
    api.patch(`/operations/tasks/${id}`, payload).then((r) => r.data),
};

export const scraperAPI = {
  scrape: (url: string, dataType = 'products', platform = '') =>
    api.post('/scraper/scrape', { url, data_type: dataType, platform }).then((r) => r.data),
  createSchedule: (task: { name: string; urls: string[]; data_type: string; interval_seconds: number; platform: string }) =>
    api.post('/scraper/schedule', task).then((r) => r.data),
  listSchedules: () =>
    api.get('/scraper/schedule').then((r) => r.data),
  deleteSchedule: (id: string) =>
    api.delete(`/scraper/schedule/${id}`).then((r) => r.data),
  toggleSchedule: (id: string) =>
    api.put(`/scraper/schedule/${id}/toggle`).then((r) => r.data),
  getHistory: (limit = 50) =>
    api.get('/scraper/history', { params: { limit } }).then((r) => r.data),
  getPriceChanges: () =>
    api.get('/scraper/price-changes').then((r) => r.data),
};

export const badgesAPI = {
  getCount: () =>
    api.get('/badges/count').then((r) => r.data),
};

export const collaborationAPI = {
  execute: (userInput: string, sessionId = '', controller?: AbortController) =>
    api.post('/collaboration/execute', { user_input: userInput, session_id: sessionId }, { timeout: API_LONG_TIMEOUT_MS, signal: controller?.signal }).then((r) => r.data),
  getBlackboards: () =>
    api.get('/collaboration/blackboards').then((r) => r.data),
};

export const approvalAPI = {
  getPending: () =>
    api.get('/approval/pending').then((r) => r.data),
  list: (status = 'all', offset = 0) =>
    api.get('/approval/requests', { params: { status, limit: 50, offset } }).then((r) => r.data),
  get: (id: string) => api.get(`/approval/requests/${encodeURIComponent(id)}`).then((r) => r.data),
  actionStatus: (key: string) => api.get(`/approval/actions/status/${encodeURIComponent(key)}`).then((r) => r.data),
  execute: (action: Record<string, unknown>) => api.post('/approval/actions/execute', action).then((r) => r.data),
  submit: (agent: string, actionType: string, description: string, params = {}, riskLevel = 'medium', idempotencyKey = crypto.randomUUID()) =>
    api.post('/approval/submit', { agent, action_type: actionType, description, params, risk_level: riskLevel, idempotency_key: idempotencyKey }).then((r) => r.data),
  approve: (requestId: string, reviewer = 'admin', note = '') =>
    api.post('/approval/approve', { request_id: requestId, reviewer, note }).then((r) => r.data),
  reject: (requestId: string, reviewer = 'admin', note = '') =>
    api.post('/approval/reject', { request_id: requestId, reviewer, note }).then((r) => r.data),
};

export const eventsAPI = {
  getHistory: (eventType = '', limit = 50) =>
    api.get('/events/history', { params: { event_type: eventType || undefined, limit } }).then((r) => r.data),
  getTriggerStatus: () =>
    api.get('/triggers/status').then((r) => r.data),
};

export const observabilityAPI = {
  getMetrics: () =>
    api.get('/observability/metrics').then((r) => r.data),
  getTraces: (limit = 20) =>
    api.get('/observability/traces', { params: { limit } }).then((r) => r.data),
  getAgentStats: () =>
    api.get('/observability/agents').then((r) => r.data),
  getPrometheus: () =>
    api.get<{ success: boolean; data: PrometheusMetrics }>('/observability/prometheus').then((r) => r.data),
  getLLMPool: () =>
    api.get<{ success: boolean; data: LLMPoolStatus }>('/observability/llm-pool').then((r) => r.data),
};

// F1: Agent 反馈 API (对接 N1 Continuous Learning)
export const feedbackAPI = {
  submit: (data: AgentFeedback) =>
    api.post('/agents/feedback', data).then((r) => r.data),
  getStats: (agentName = '', days = 7) =>
    api.get<{ success: boolean; data: FeedbackStats | FeedbackStats[] }>('/agents/feedback/stats', {
      params: { agent_name: agentName, days },
    }).then((r) => r.data),
  aggregate: (agentName: string, days = 7) =>
    api.post('/agents/feedback/aggregate', null, { params: { agent_name: agentName, days } }).then((r) => r.data),
};

export const agentWorkAPI = {
  list: (sessionId: string) => api.get(`/agent-work/sessions/${encodeURIComponent(sessionId)}`).then((r) => r.data),
  update: (workId: string, payload: { status?: string; assignee?: string; actor?: string; manual_proof?: string }) =>
    api.patch(`/agent-work/${encodeURIComponent(workId)}`, payload).then((r) => r.data),
};

// F1: Ontology API (对接 N2 Palantir Ontology)
export const ontologyAPI = {
  getSchema: () =>
    api.get<{ success: boolean; data: OntologySchema }>('/ontology/schema').then((r) => r.data),
  getGraph: (entityType: string, entityId: string, maxPerLink = 10) =>
    api.get<{ success: boolean; data: GraphData }>('/ontology/graph', {
      params: { entity_type: entityType, entity_id: entityId, max_per_link: maxPerLink },
    }).then((r) => r.data),
  addRelation: (data: {
    source_type: string;
    source_id: string;
    target_type: string;
    target_id: string;
    link_type: string;
    properties?: Record<string, unknown>;
  }) => api.post('/ontology/relations', data).then((r) => r.data),
  removeRelation: (data: {
    source_type: string;
    source_id: string;
    target_type: string;
    target_id: string;
    link_type: string;
  }) => api.delete('/ontology/relations', { data }).then((r) => r.data),
  inferRelations: (relationKind = 'all') =>
    api.post('/ontology/infer', null, { params: { relation_kind: relationKind } }).then((r) => r.data),
  getStats: () =>
    api.get<{ success: boolean; data: OntologyStats }>('/ontology/stats').then((r) => r.data),
  reload: () =>
    api.post('/ontology/reload').then((r) => r.data),
  // v2.1.0 新增:Agentic Landing Page
  listLandings: (limit = 50) =>
    api.get<{ success: boolean; data: AgenticLandingPage[]; count?: number }>('/ontology/landing-pages', { params: { limit } }).then((r) => r.data),
  generateLanding: (productId: string, targetAudience = '') =>
    api.post<{ success: boolean; data: AgenticLandingPage; error?: string }>('/ontology/landing-page/generate', null, { params: { product_id: productId, target_audience: targetAudience }, timeout: API_LONG_TIMEOUT_MS }).then((r) => r.data),
  getLanding: (productId: string, version = 0) =>
    api.get<{ success: boolean; data: AgenticLandingPage; error?: string }>(`/ontology/landing-page/${productId}`, { params: { version } }).then((r) => r.data),
  deleteLanding: (landingId: string) =>
    api.delete<{ success: boolean; error?: string }>(`/ontology/landing-page/${landingId}`).then((r) => r.data),
};

export const guardrailsAPI = {
  getStats: () =>
    api.get('/guardrails/stats').then((r) => r.data),
  getConfig: () =>
    api.get('/guardrails/config').then((r) => r.data),
  updateConfig: (config: Record<string, unknown>) =>
    api.put('/guardrails/config', config).then((r) => r.data),
  addForbiddenKeyword: (keyword: string) =>
    api.post('/guardrails/forbidden-keywords', { keyword }).then((r) => r.data),
  removeForbiddenKeyword: (keyword: string) =>
    api.delete(`/guardrails/forbidden-keywords/${encodeURIComponent(keyword)}`).then((r) => r.data),
  addSensitivePattern: (pattern: string) =>
    api.post('/guardrails/sensitive-patterns', { pattern }).then((r) => r.data),
  removeSensitivePattern: (pattern: string) =>
    api.delete(`/guardrails/sensitive-patterns/${encodeURIComponent(pattern)}`).then((r) => r.data),
};

export const attributionAPI = {
  recordTouchpoint: (data: { user_id: string; touchpoint_type: string; channel: string; campaign_id?: string; cost?: number; metadata?: Record<string, unknown> }) =>
    api.post('/attribution/touchpoints', data).then((r) => r.data),
  recordConversion: (data: { user_id: string; conversion_type: string; value?: number; product_id?: string; metadata?: Record<string, unknown> }) =>
    api.post('/attribution/conversions', data).then((r) => r.data),
  getOverall: (model: string, startDate?: string, endDate?: string) =>
    api.get('/attribution/overall', { params: { model, start_date: startDate, end_date: endDate } }).then((r) => r.data),
  compare: (startDate?: string, endDate?: string) =>
    api.get('/attribution/compare', { params: { start_date: startDate, end_date: endDate } }).then((r) => r.data),
  getPaths: (startDate?: string, endDate?: string, limit = 100) =>
    api.get('/attribution/paths', { params: { start_date: startDate, end_date: endDate, limit } }).then((r) => r.data),
  getChannelPerformance: (startDate?: string, endDate?: string) =>
    api.get('/attribution/channels/performance', { params: { start_date: startDate, end_date: endDate } }).then((r) => r.data),
  calculate: (data: { user_id: string; conversion_id: string; model: string }) =>
    api.post('/attribution/calculate', data).then((r) => r.data),
  save: (model: string, startDate?: string, endDate?: string) =>
    api.post('/attribution/save', null, { params: { model, start_date: startDate, end_date: endDate } }).then((r) => r.data),
  getHistory: (model?: string, limit = 50) =>
    api.get('/attribution/history', { params: { model, limit } }).then((r) => r.data),
};

export const competitorMonitorAPI = {
  getPrice: (productName: string, platform = 'amazon') =>
    api.get('/tools/call', { params: { name: 'monitor_competitor_price', args: JSON.stringify({ product_name: productName, platform }) } }).then((r) => r.data),
  getReviews: (productName: string, platform = 'amazon') =>
    api.get('/tools/call', { params: { name: 'analyze_competitor_reviews', args: JSON.stringify({ product_name: productName, platform }) } }).then((r) => r.data),
  compareListings: (productName: string, platform = 'amazon') =>
    api.get('/tools/call', { params: { name: 'compare_listings', args: JSON.stringify({ product_name: productName, platform }) } }).then((r) => r.data),
};

export const pricingAdvisorAPI = {
  suggest: (productName: string, platform = 'amazon', targetMarket = 'US') =>
    api.get('/tools/call', { params: { name: 'suggest_pricing', args: JSON.stringify({ product_name: productName, platform, target_market: targetMarket }) } }).then((r) => r.data),
  simulate: (productName: string, discountType = 'percentage', discountValue = 10, platform = 'amazon') =>
    api.get('/tools/call', { params: { name: 'simulate_promotion', args: JSON.stringify({ product_name: productName, discount_type: discountType, discount_value: discountValue, platform }) } }).then((r) => r.data),
  calculateCrossBorder: (productName: string, basePrice: number, targetMarket = 'US', platform = 'amazon') =>
    api.get('/tools/call', { params: { name: 'calculate_crossborder_price', args: JSON.stringify({ product_name: productName, base_price: basePrice, target_market: targetMarket, platform }) } }).then((r) => r.data),
};

export const ordersAPI = {
  get: (id: string) => api.get(`/orders/${encodeURIComponent(id)}`).then((r) => r.data),
  list: (status = 'all', limit = 50, platform = '') =>
    api.get('/orders', { params: { status, limit, platform } }).then((r) => r.data),
};

export const orderManagerAPI = {
  trackStatus: (orderId: string, platform = 'amazon') =>
    api.get('/tools/call', { params: { name: 'track_order_status', args: JSON.stringify({ order_id: orderId, platform }) } }).then((r) => r.data),
  getDetails: (orderId: string, platform = 'amazon') =>
    api.get('/tools/call', { params: { name: 'get_order_details', args: JSON.stringify({ order_id: orderId, platform }) } }).then((r) => r.data),
  handleException: (orderId: string, exceptionType: string, description = '') =>
    api.get('/tools/call', { params: { name: 'handle_order_exception', args: JSON.stringify({ order_id: orderId, exception_type: exceptionType, description }) } }).then((r) => r.data),
};

export const complianceCheckerAPI = {
  checkProduct: (productName: string, targetMarket = 'EU', category = 'general') =>
    api.get('/tools/call', { params: { name: 'check_product_compliance', args: JSON.stringify({ product_name: productName, target_market: targetMarket, category }) } }).then((r) => r.data),
  checkListing: (productName: string, platform = 'amazon', listingContent = '') =>
    api.get('/tools/call', { params: { name: 'check_listing_compliance', args: JSON.stringify({ product_name: productName, platform, listing_content: listingContent }) } }).then((r) => r.data),
  checkTax: (productName: string, targetMarket = 'EU', price = 0, category = 'general') =>
    api.get('/tools/call', { params: { name: 'check_tax_compliance', args: JSON.stringify({ product_name: productName, target_market: targetMarket, price, category }) } }).then((r) => r.data),
};

export const commentInsightAPI = {
  analyzeSentiment: (productId: string, dimension = 'all') =>
    api.get('/tools/call', { params: { name: 'analyze_review_sentiment', args: JSON.stringify({ product_id: productId, dimension }) } }).then((r) => r.data),
  extractKeywords: (productId: string, timeRange = '30d') =>
    api.get('/tools/call', { params: { name: 'extract_review_keywords', args: JSON.stringify({ product_id: productId, time_range: timeRange }) } }).then((r) => r.data),
  detectTrends: (productId: string, metric = 'sentiment', period = '7d') =>
    api.get('/tools/call', { params: { name: 'detect_review_trends', args: JSON.stringify({ product_id: productId, metric, period }) } }).then((r) => r.data),
  generateReport: (productId: string, reportType = 'comprehensive') =>
    api.get('/tools/call', { params: { name: 'generate_review_report', args: JSON.stringify({ product_id: productId, report_type: reportType }) } }).then((r) => r.data),
};

export const customerIntelligenceAPI = {
  segment: (platform: string, segmentType = 'rfm') =>
    api.get('/tools/call', { params: { name: 'segment_customers', args: JSON.stringify({ platform, segment_type: segmentType }) } }).then((r) => r.data),
  predictChurn: (platform: string, lookbackDays = 90) =>
    api.get('/tools/call', { params: { name: 'predict_churn', args: JSON.stringify({ platform, lookback_days: lookbackDays }) } }).then((r) => r.data),
  calculateCLV: (platform: string, customerId = '') =>
    api.get('/tools/call', { params: { name: 'calculate_clv', args: JSON.stringify({ platform, customer_id: customerId }) } }).then((r) => r.data),
  getRetentionStrategy: (segment: string, platform: string) =>
    api.get('/tools/call', { params: { name: 'generate_retention_strategy', args: JSON.stringify({ segment, platform }) } }).then((r) => r.data),
};

export const afterSalesAPI = {
  classifyIssue: (orderId: string, issueDescription: string) =>
    api.get('/tools/call', { params: { name: 'classify_after_sales_issue', args: JSON.stringify({ order_id: orderId, issue_description: issueDescription }) } }).then((r) => r.data),
  generateRefundPlan: (orderId: string, issueType: string, refundReason: string) =>
    api.get('/tools/call', { params: { name: 'generate_refund_plan', args: JSON.stringify({ order_id: orderId, issue_type: issueType, refund_reason: refundReason }) } }).then((r) => r.data),
  generateReturnLabel: (orderId: string, returnReason: string, platform: string) =>
    api.get('/tools/call', { params: { name: 'generate_return_label', args: JSON.stringify({ order_id: orderId, return_reason: returnReason, platform }) } }).then((r) => r.data),
  suggestCompensation: (customerTier: string, issueSeverity: string, orderValue: number) =>
    api.get('/tools/call', { params: { name: 'suggest_compensation', args: JSON.stringify({ customer_tier: customerTier, issue_severity: issueSeverity, order_value: orderValue }) } }).then((r) => r.data),
  escalateIssue: (orderId: string, reason: string, urgency: string) =>
    api.get('/tools/call', { params: { name: 'escalate_issue', args: JSON.stringify({ order_id: orderId, reason, urgency }) } }).then((r) => r.data),
};

export const seoAdvisorAPI = {
  researchKeywords: (productName: string, platform = 'amazon', market = 'US') =>
    api.get('/tools/call', { params: { name: 'research_keywords', args: JSON.stringify({ product_name: productName, platform, market }) } }).then((r) => r.data),
  optimizeListing: (productName: string, platform = 'amazon', currentTitle = '', currentKeywords = '') =>
    api.get('/tools/call', { params: { name: 'optimize_listing_seo', args: JSON.stringify({ product_name: productName, platform, current_title: currentTitle, current_keywords: currentKeywords }) } }).then((r) => r.data),
  trackRanking: (productName: string, platform = 'amazon', keywords = '') =>
    api.get('/tools/call', { params: { name: 'track_keyword_ranking', args: JSON.stringify({ product_name: productName, platform, keywords }) } }).then((r) => r.data),
};

export const abTestAPI = {
  create: (data: { name: string; test_type: string; description?: string }) =>
    api.post('/ab-tests', data).then((r) => r.data),
  addVariant: (expId: number, data: { variant_name: string; content: string; variant_type?: string }) =>
    api.post(`/ab-tests/${expId}/variants`, data).then((r) => r.data),
  start: (expId: number) =>
    api.post(`/ab-tests/${expId}/start`).then((r) => r.data),
  getResults: (expId: number) =>
    api.get(`/ab-tests/${expId}/results`).then((r) => r.data),
  list: (status?: string) =>
    api.get('/ab-tests', { params: { status } }).then((r) => r.data),
  assign: (expId: number, userId: string) =>
    api.get(`/ab-tests/${expId}/assign`, { params: { user_id: userId } }).then((r) => r.data),
};

export const qualityAPI = {
  feedback: (evaluationId: number, rating: number, feedback = '') =>
    api.post('/quality/feedback', { evaluation_id: evaluationId, rating, feedback }).then((r) => r.data),
  trends: (agentName?: string, intent?: string, days = 30) =>
    api.get('/quality/trends', { params: { agent_name: agentName, intent, days } }).then((r) => r.data),
  summary: (days = 7) =>
    api.get('/quality/summary', { params: { days } }).then((r) => r.data),
};

export const exportAPI = {
  products: (format = 'csv', platform = 'all', category = 'all') =>
    api.get('/export/products', { params: { format, platform, category }, responseType: format === 'csv' ? 'blob' : 'json' }).then((r) => r.data),
  orders: (format = 'csv', platform = 'all', status = 'all', days = 30) =>
    api.get('/export/orders', { params: { format, platform, status, days }, responseType: format === 'csv' ? 'blob' : 'json' }).then((r) => r.data),
  reviews: (format = 'csv', platform = 'all', sentiment = 'all', days = 30) =>
    api.get('/export/reviews', { params: { format, platform, sentiment, days }, responseType: format === 'csv' ? 'blob' : 'json' }).then((r) => r.data),
  report: (reportType = 'daily', format = 'json', days = 7) =>
    api.get('/export/report', { params: { report_type: reportType, format, days } }).then((r) => r.data),
};

export const socialAPI = {
  listAccounts: (platform?: string) =>
    api.get('/social/accounts', { params: { platform } }).then((r) => r.data),
  addAccount: (data: { platform: string; account_name: string; access_token?: string }) =>
    api.post('/social/accounts', data).then((r) => r.data),
  createPost: (data: { account_id: number; content_type: string; title?: string; body: string; hashtags?: string[]; scheduled_at?: string }) =>
    api.post('/social/posts', data).then((r) => r.data),
  publishPost: (postId: number) =>
    api.post(`/social/posts/${postId}/publish`).then((r) => r.data),
  getCalendar: (days = 30) =>
    api.get('/social/calendar', { params: { days } }).then((r) => r.data),
  getPerformance: (accountId?: number, days = 30) =>
    api.get('/social/performance', { params: { account_id: accountId, days } }).then((r) => r.data),
};

export const platformAPI = {
  list: () =>
    api.get('/platforms').then((r) => r.data),
  connect: (platform: string, config: Record<string, string>) =>
    api.post(`/platforms/${platform}/connect`, null, { params: { redirect_uri: config.redirect_uri || '' } }).then((r) => r.data),
  getStatus: (platform: string) =>
    api.get(`/platforms/${platform}/status`).then((r) => r.data),
  sync: (platform: string) =>
    api.post(`/platforms/${platform}/sync`).then((r) => r.data),
  testConnection: (platform: string) =>
    api.post(`/platforms/${platform}/test`).then((r) => r.data),
  saveCredentials: (platform: string, credentials: Record<string, string>) =>
    api.post(`/platforms/${platform}/credentials`, credentials).then((r) => r.data),
  getCredentials: (platform: string) =>
    api.get(`/platforms/${platform}/credentials`).then((r) => r.data),
  getProducts: (platform: string, limit = 50) =>
    api.get(`/platforms/${platform}/products`, { params: { limit } }).then((r) => r.data),
  getOrders: (platform: string, params?: Record<string, unknown>) =>
    api.get(`/platforms/${platform}/orders`, { params }).then((r) => r.data),

  getInventory: (platform: string, skus?: string[]) =>
    api.get(`/platforms/${platform}/inventory`, { params: skus ? { skus: skus.join(',') } : {} }).then((r) => r.data),
  getReviews: (platform: string, productId?: string, limit = 50) =>
    api.get(`/platforms/${platform}/reviews`, { params: { product_id: productId, limit } }).then((r) => r.data),
};

export const pipelineAPI = {
  listJobs: () =>
    api.get('/pipeline/jobs').then((r) => r.data),
  createJob: (data: { job_name: string; job_type: string; source: string; config?: Record<string, unknown> }) =>
    api.post('/pipeline/jobs', data).then((r) => r.data),
  runJob: (jobId: number) =>
    api.post(`/pipeline/jobs/${jobId}/run`).then((r) => r.data),
  runAll: () =>
    api.post('/pipeline/run-all').then((r) => r.data),
  getQualityReport: () =>
    api.get('/pipeline/quality-report').then((r) => r.data),
  getQualityRules: () =>
    api.get('/pipeline/quality-rules').then((r) => r.data),
  getJobHistory: (jobId: number) =>
    api.get(`/pipeline/jobs/${jobId}/history`).then((r) => r.data),
};

export const auditAPI = {
  getLogs: (filters?: Record<string, unknown>) =>
    api.get('/audit/logs', { params: filters }).then((r) => r.data),
  getComplianceReport: (days = 30) =>
    api.get('/audit/compliance-report', { params: { days } }).then((r) => r.data),
  verifyIntegrity: (logId: number) =>
    api.get(`/audit/logs/${logId}/verify`).then((r) => r.data),
};

export const tenantAPI = {
  list: () =>
    api.get('/tenants').then((r) => r.data),
  create: (data: { name: string; plan?: string; owner_user_id?: string }) =>
    api.post('/tenants', data).then((r) => r.data),
  get: (tenantId: string) =>
    api.get(`/tenants/${tenantId}`).then((r) => r.data),
  getUsage: (tenantId: string) =>
    api.get(`/tenants/${tenantId}/usage`).then((r) => r.data),
  getMembers: (tenantId: string) =>
    api.get(`/tenants/${tenantId}/members`).then((r) => r.data),
};

export const knowledgeIngestAPI = {
  ingestUrl: (url: string, selector = '', category = 'general') =>
    api.post('/knowledge-base/ingest/url', { url, selector, category }).then((r) => r.data),
  ingestFile: (filePath: string, category = 'general') =>
    api.post('/knowledge-base/ingest/file', { file_path: filePath, category }).then((r) => r.data),
  extractFromReviews: (platform = 'all', minRating?: number) =>
    api.post('/knowledge-base/ingest/reviews', { platform, min_rating: minRating }).then((r) => r.data),
  extractFromChats: (minFrequency = 3) =>
    api.post('/knowledge-base/ingest/chats', { min_frequency: minFrequency }).then((r) => r.data),
  listSources: () =>
    api.get('/knowledge-base/ingest/sources').then((r) => r.data),
  addSource: (data: { source_type: string; name: string; config?: Record<string, unknown> }) =>
    api.post('/knowledge-base/ingest/sources', data).then((r) => r.data),
};

export const dashboardCustomAPI = {
  getData: (userId = 'default', timeRange = '7d') =>
    api.get('/dashboard/custom', { params: { user_id: userId, time_range: timeRange } }).then((r) => r.data),
  saveLayout: (data: { user_id: string; layout_name: string; widgets: unknown[]; time_range?: string }) =>
    api.post('/dashboard/layout', data).then((r) => r.data),
  listLayouts: (userId = 'default') =>
    api.get('/dashboard/layouts', { params: { user_id: userId } }).then((r) => r.data),
  getComparison: (metric: string, timeRange = '7d') =>
    api.get('/dashboard/comparison', { params: { metric, time_range: timeRange } }).then((r) => r.data),
};

export const batchAPI = {
  create: (data: { operation_type: string; target_type: string; target_ids: string[]; params?: Record<string, unknown> }) =>
    api.post('/batch', data).then((r) => r.data),
  execute: (batchId: number) =>
    api.post(`/batch/${batchId}/execute`).then((r) => r.data),
  getStatus: (batchId: number) =>
    api.get(`/batch/${batchId}`).then((r) => r.data),
  list: (status?: string, limit = 20) =>
    api.get('/batch', { params: { status, limit } }).then((r) => r.data),
};

export const priceMonitorAPI = {
  getTrend: (productId: string, platform = '', days = 30) =>
    api.get(`/price-monitor/trend/${productId}`, { params: { platform, days } }).then(r => r.data),
  getAnomalies: (threshold = 10) =>
    api.get('/price-monitor/anomalies', { params: { threshold } }).then(r => r.data),
  getComparison: (platform = '') =>
    api.get('/price-monitor/comparison', { params: { platform } }).then(r => r.data),
  getAlerts: () =>
    api.get('/price-monitor/alerts').then(r => r.data),
  recordPrice: (data: { product_id: string; platform: string; price: number; competitor_price?: number }) =>
    api.post('/price-monitor/record', data).then(r => r.data),
};

export const rulesAPI = {
  getDomainRules: (platform: string) =>
    api.get(`/rules/domain/${platform}`).then((r) => r.data),
  getPlatformRules: (platform: string) =>
    api.get(`/rules/platform/${platform}`).then((r) => r.data),
  updateDomainRules: (platform: string, rules: Record<string, unknown>) =>
    api.put(`/rules/domain/${platform}`, rules).then((r) => r.data),
  updatePlatformRules: (platform: string, rules: Record<string, unknown>) =>
    api.put(`/rules/platform/${platform}`, rules).then((r) => r.data),
  listPlatforms: () =>
    api.get('/rules/platforms').then((r) => r.data),
};

export const taskSchedulerAPI = {
  listTasks: () =>
    api.get('/scheduler/tasks').then((r) => r.data),
  createTask: (data: { name: string; task_type: string; handler_name: string; params?: Record<string, unknown>; trigger_config?: Record<string, unknown>; enabled?: boolean }) =>
    api.post('/scheduler/tasks', data).then((r) => r.data),
  deleteTask: (taskId: string) =>
    api.delete(`/scheduler/tasks/${taskId}`).then((r) => r.data),
  toggleTask: (taskId: string) =>
    api.patch(`/scheduler/tasks/${taskId}/toggle`).then((r) => r.data),
  getTask: (taskId: string) =>
    api.get(`/scheduler/tasks/${taskId}`).then((r) => r.data),
  getStatus: () =>
    api.get('/scheduler/status').then((r) => r.data),
  start: () =>
    api.post('/scheduler/start').then((r) => r.data),
  stop: () =>
    api.post('/scheduler/stop').then((r) => r.data),
  getTemplates: () =>
    api.get('/scheduler/templates').then((r) => r.data),
  quickStart: (data: { platform?: string; product_urls?: string[]; interval_minutes?: number; max_reviews_per_run?: number; name?: string }) =>
    api.post('/scheduler/quick-start', data).then((r) => r.data),
};

// F15: Memory Browser API (对接 5 类记忆系统)
export const memoryAPI = {
  getStats: () =>
    api.get<{ success: boolean; data: MemoryStats }>('/memory/stats').then((r) => r.data),
  listProfiles: (limit = 50, offset = 0) =>
    api.get<{ success: boolean; data: UserProfileDetail[]; total: number }>('/memory/profiles', {
      params: { limit, offset },
    }).then((r) => r.data),
  getProfileDetail: (userId: string) =>
    api.get<{ success: boolean; data: Record<string, unknown> }>(`/memory/profiles/${userId}`).then((r) => r.data),
  listEpisodes: (userId = '', limit = 50, offset = 0) =>
    api.get<{ success: boolean; data: EpisodicMemoryEntry[]; count: number }>('/memory/episodes', {
      params: { user_id: userId, limit, offset },
    }).then((r) => r.data),
  listEntities: (userId = '', entityType = '', limit = 50, offset = 0) =>
    api.get<{ success: boolean; data: EntityMemoryEntry[]; count: number }>('/memory/entities', {
      params: { user_id: userId, entity_type: entityType, limit, offset },
    }).then((r) => r.data),
  listProcedural: (agentName = '', successOnly = false, limit = 50, offset = 0) =>
    api.get<{ success: boolean; data: ProceduralApproach[]; count: number }>('/memory/procedural', {
      params: { agent_name: agentName, success_only: successOnly, limit, offset },
    }).then((r) => r.data),
  listHandoffs: (userId = '', limit = 50, offset = 0) =>
    api.get<{ success: boolean; data: SessionHandoffEntry[]; count: number }>('/memory/handoffs', {
      params: { user_id: userId, limit, offset },
    }).then((r) => r.data),
  consolidate: (userId = '', sessionId = '') =>
    api.post<{ success: boolean; data?: { consolidated_count: number }; message?: string; error?: string }>('/memory/consolidate', null, {
      params: { user_id: userId, session_id: sessionId },
    }).then((r) => r.data),
};

// v2.1.0 M1: Skill Market API — 动态技能沉淀与复用
export const skillMarketAPI = {
  list: (category = '', tag = '', creator = '', source = '', limit = 50, offset = 0) =>
    api.get<{ success: boolean; data: SkillMarketEntry[]; count: number }>('/skill-market/list', {
      params: { category, tag, creator, source, limit, offset },
    }).then((r) => r.data),
  search: (q: string, limit = 20) =>
    api.get<{ success: boolean; data: SkillMarketEntry[]; count: number }>('/skill-market/search', {
      params: { q, limit },
    }).then((r) => r.data),
  get: (skillId: string) =>
    api.get<{ success: boolean; data: SkillMarketEntry }>(`/skill-market/${skillId}`).then((r) => r.data),
  publish: (data: {
    name: string;
    description: string;
    skill_yaml: string;
    skill_body: string;
    category?: string;
    tags?: string[];
    references?: Record<string, unknown>;
    source?: string;
    creator?: string;
  }) => api.post<{ success: boolean; data?: { skill_id: string; name: string; version: string }; error?: string }>('/skill-market/publish', data).then((r) => r.data),
  clone: (skillId: string, newName: string, creator = 'anonymous') =>
    api.post<{ success: boolean; data?: { skill_id: string }; error?: string }>(`/skill-market/${skillId}/clone`, null, {
      params: { new_name: newName, creator },
    }).then((r) => r.data),
  rate: (skillId: string, rating: number, userId = 'anonymous') =>
    api.post<{ success: boolean }>(`/skill-market/${skillId}/rate`, null, {
      params: { rating, user_id: userId },
    }).then((r) => r.data),
  recordUsage: (skillId: string, success: boolean, feedbackType = '', durationMs = 0, sessionId = '') =>
    api.post<{ success: boolean }>(`/skill-market/${skillId}/usage`, null, {
      params: { success, feedback_type: feedbackType, duration_ms: durationMs, session_id: sessionId },
    }).then((r) => r.data),
  stats: () =>
    api.get<{ success: boolean; data: SkillMarketStats }>('/skill-market/stats').then((r) => r.data),
};

// v2.1.0 M2: Benchmark API — 行业基准线查询与对比
export const benchmarkAPI = {
  list: (categoryL3 = '', region = '', metricName = '', limit = 50) =>
    api.get<{ success: boolean; data: IndustryBenchmark[]; count: number }>('/benchmarks/list', {
      params: { category_l3: categoryL3, region, metric_name: metricName, limit },
    }).then((r) => r.data),
  get: (categoryL3: string, metricName: string, region = 'global', timeBucket = 'monthly') =>
    api.get<{ success: boolean; data: IndustryBenchmark | null; error?: string }>('/benchmarks/get', {
      params: { category_l3: categoryL3, metric_name: metricName, region, time_bucket: timeBucket },
    }).then((r) => r.data),
  compare: (myValue: number, categoryL3: string, metricName: string, region = 'global', timeBucket = 'monthly') =>
    api.get<{ success: boolean; data: BenchmarkComparison }>('/benchmarks/compare', {
      params: { my_value: myValue, category_l3: categoryL3, metric_name: metricName, region, time_bucket: timeBucket },
    }).then((r) => r.data),
  aggregate: () =>
    api.post<{ success: boolean; data: { aggregated_count: number; categories?: string[]; error?: string } }>('/benchmarks/aggregate').then((r) => r.data),
  categories: () =>
    api.get<{ success: boolean; data: string[] }>('/benchmarks/categories').then((r) => r.data),
  metrics: (categoryL3 = '') =>
    api.get<{ success: boolean; data: string[] }>('/benchmarks/metrics', {
      params: { category_l3: categoryL3 },
    }).then((r) => r.data),
};

// 演示工具:注入/重置演示数据、立即触发主动预警扫描(用于验证 A/B/C 三类能力)
export const demoAPI = {
  seed: () => api.post('/demo/seed').then((r) => r.data),
  scan: () => api.post('/demo/scan').then((r) => r.data),
};

export default api;
