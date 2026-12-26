import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { useDebounce } from '../hooks/useDebounce';
import {
  BarChart as ReBarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import {
  Eye, BarChart3, Activity, Zap, Cpu, Wrench, RefreshCw,
  Search, Bot, MessageSquare, Package, ServerCog,
} from 'lucide-react';
import { observabilityAPI } from '../services/api';
import BarChart from '../components/charts/BarChart';
import type { ObservabilityMetrics, AgentTrace, AgentStat, PrometheusMetrics, LLMPoolStatus } from '../types';

const agentIconMap: Record<string, typeof Bot> = {
  customer_service: MessageSquare,
  marketing: Zap,
  content: BarChart3,
  supply_chain: Package,
  analytics: Activity,
  general: Bot,
};

const CHART_COLORS = ['#3b82f6', '#8b5cf6', '#ec4899', '#f59e0b', '#10b981', '#06b6d4', '#ef4444', '#6366f1'];

interface MetricCardProps {
  label: string;
  value: string | number;
  icon?: typeof Eye;
  iconColor?: string;
  valueColor?: string;
}

function MetricCard({ label, value, icon: Icon, iconColor = 'text-neutral-400', valueColor = 'text-neutral-100' }: MetricCardProps) {
  return (
    <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-neutral-400">{label}</p>
        {Icon && <Icon size={14} className={iconColor} />}
      </div>
      <p className={`text-lg font-semibold mt-1 ${valueColor}`}>{value}</p>
    </div>
  );
}

export default function ObservabilityPage() {
  const [metrics, setMetrics] = useState<ObservabilityMetrics | null>(null);
  const [promMetrics, setPromMetrics] = useState<PrometheusMetrics | null>(null);
  const [traces, setTraces] = useState<AgentTrace[]>([]);
  const [agentStats, setAgentStats] = useState<AgentStat[]>([]);
  const [llmPool, setLlmPool] = useState<LLMPoolStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filterAgent, setFilterAgent] = useState('');
  const [searchTrace, setSearchTrace] = useState('');

  const fetchData = async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    try {
      const [m, t, as, pm, lp] = await Promise.all([
        observabilityAPI.getMetrics().catch(() => null),
        observabilityAPI.getTraces(30).catch(() => ({ traces: [] })),
        observabilityAPI.getAgentStats().catch(() => ({ agents: [] })),
        observabilityAPI.getPrometheus().catch(() => null),
        observabilityAPI.getLLMPool().catch(() => null),
      ]);
      setMetrics(m);
      setTraces(t.traces || []);
      setAgentStats(as.agents || []);
      setPromMetrics(pm?.data || null);
      setLlmPool(lp?.data || null);
    } catch {
      // silent
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(() => fetchData(true), 60000);
    return () => clearInterval(interval);
  }, []);

  // F7: 搜索防抖,避免每次按键都触发过滤
  const debouncedSearchTrace = useDebounce(searchTrace, 300);

  const filteredTraces = traces.filter(t => {
    if (filterAgent && t.agent_name !== filterAgent) return false;
    if (debouncedSearchTrace && !t.user_input.toLowerCase().includes(debouncedSearchTrace.toLowerCase())) return false;
    return true;
  });

  const uniqueAgents = [...new Set(traces.map(t => t.agent_name))];

  const formatLatency = (ms: number) => {
    if (ms < 1000) return `${ms}ms`;
    return `${(ms / 1000).toFixed(1)}s`;
  };

  const formatDuration = (sec: number) => {
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
  };

  // F5: 准备图表数据
  const agentExecData = promMetrics
    ? Object.entries(promMetrics.agent_executions.by_agent)
        .map(([name, data]) => ({ name, count: data.count, avgDuration: Number((data.avg_duration_s * 1000).toFixed(0)) }))
        .sort((a, b) => b.count - a.count)
        .slice(0, 8)
    : [];

  const toolCallData = promMetrics
    ? Object.entries(promMetrics.tool_calls.by_tool)
        .map(([name, count]) => ({ name, count }))
        .sort((a, b) => b.count - a.count)
        .slice(0, 10)
    : [];

  const llmLatencyData = promMetrics?.llm_latency?.buckets
    ? promMetrics.llm_latency.buckets
        .filter(b => b.le !== "+Inf")
        .map(b => ({ name: `${Number(b.le).toFixed(1)}s`, count: b.count }))
    : [];

  const supervisorData = promMetrics
    ? [
        { name: '子任务总数', count: promMetrics.supervisor.subtasks_total },
        { name: '重规划次数', count: promMetrics.supervisor.replans_total },
        { name: '重规划尝试', count: promMetrics.supervisor.replan_attempts },
      ]
    : [];

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-20 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">系统可观测性</h1>
          <p className="text-sm text-neutral-400 mt-1">全链路监控 Agent 性能、延迟、错误率与 Token 消耗</p>
        </div>
        <button
          onClick={() => fetchData(true)}
          className="p-2 bg-neutral-800 rounded-lg hover:bg-neutral-700 transition-colors"
          aria-label="刷新"
        >
          <RefreshCw size={16} className={`text-neutral-400 ${refreshing ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* F5: 10+ 指标卡片 */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
        <MetricCard
          label="总请求"
          value={promMetrics?.http.requests_total ?? (metrics?.total_requests ?? 0).toLocaleString()}
          icon={Activity}
          iconColor="text-info-400"
        />
        <MetricCard
          label="错误率"
          value={`${(promMetrics?.http.error_rate ?? metrics?.error_rate ?? 0).toFixed(2)}%`}
          icon={Eye}
          valueColor={(promMetrics?.http.error_rate ?? metrics?.error_rate ?? 0) > 5 ? 'text-red-400' : 'text-green-400'}
        />
        <MetricCard
          label="P95 延迟"
          value={formatLatency(promMetrics?.llm_latency.p95_ms || metrics?.p95_latency_ms || 0)}
          icon={Zap}
          iconColor="text-warning-400"
          valueColor="text-warning-400"
        />
        <MetricCard
          label="进行中请求"
          value={promMetrics?.http.in_progress ?? 0}
          icon={RefreshCw}
          iconColor="text-brand-400"
        />
        <MetricCard
          label="LLM 调用"
          value={(promMetrics?.llm_calls.total ?? 0).toLocaleString()}
          icon={Cpu}
          iconColor="text-brand-400"
          valueColor="text-brand-400"
        />
        <MetricCard
          label="工具调用"
          value={(promMetrics?.tool_calls.total ?? metrics?.total_tool_calls ?? 0).toLocaleString()}
          icon={Wrench}
          iconColor="text-info-400"
          valueColor="text-info-400"
        />
        <MetricCard
          label="Agent 执行"
          value={(promMetrics?.agent_executions.total ?? 0).toLocaleString()}
          icon={Bot}
          iconColor="text-purple-400"
        />
        <MetricCard
          label="Supervisor 重规划"
          value={promMetrics?.supervisor.replans_total ?? 0}
          icon={RefreshCw}
          iconColor="text-orange-400"
          valueColor={promMetrics && promMetrics.supervisor.replans_total > 0 ? 'text-orange-400' : 'text-neutral-100'}
        />
        <MetricCard
          label="子任务总数"
          value={promMetrics?.supervisor.subtasks_total ?? 0}
          icon={Package}
          iconColor="text-neutral-400"
        />
        <MetricCard
          label="Token 消耗"
          value={`${((metrics?.total_llm_tokens ?? 0) / 1000).toFixed(1)}K`}
          icon={BarChart3}
          iconColor="text-brand-400"
          valueColor="text-brand-400"
        />
        <MetricCard
          label="平均延迟"
          value={formatLatency(metrics?.avg_latency_ms ?? 0)}
          icon={Activity}
        />
        <MetricCard
          label="运行时长"
          value={formatDuration(metrics?.uptime_seconds ?? 0)}
          icon={Eye}
          valueColor="text-green-400"
        />
      </div>

      {/* F16: LLM 专用线程池监控 */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <ServerCog size={16} className="text-brand-400" />
            <h3 className="text-sm font-semibold text-neutral-200">LLM 专用线程池</h3>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
                llmPool?.is_initialized
                  ? 'bg-success-500/15 text-success-400'
                  : 'bg-neutral-700 text-neutral-400'
              }`}
            >
              {llmPool?.is_initialized ? '已初始化' : '未初始化'}
            </span>
          </div>
          {llmPool && (
            <span className="text-[10px] text-neutral-500 font-mono">
              {llmPool.thread_name_prefix}-*
            </span>
          )}
        </div>
        {llmPool ? (
          <div className="space-y-3">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div className="bg-neutral-800/40 rounded-lg p-2.5">
                <p className="text-[10px] text-neutral-500">最大线程</p>
                <p className="text-lg font-semibold text-neutral-100 mt-0.5">{llmPool.max_workers}</p>
              </div>
              <div className="bg-neutral-800/40 rounded-lg p-2.5">
                <p className="text-[10px] text-neutral-500">存活线程</p>
                <p className="text-lg font-semibold text-info-400 mt-0.5">{llmPool.active_threads}</p>
              </div>
              <div className="bg-neutral-800/40 rounded-lg p-2.5">
                <p className="text-[10px] text-neutral-500">空闲线程</p>
                <p className="text-lg font-semibold text-success-400 mt-0.5">{llmPool.idle_threads}</p>
              </div>
              <div className="bg-neutral-800/40 rounded-lg p-2.5">
                <p className="text-[10px] text-neutral-500">排队任务</p>
                <p
                  className={`text-lg font-semibold mt-0.5 ${
                    llmPool.pending_tasks > 0 ? 'text-warning-400' : 'text-neutral-100'
                  }`}
                >
                  {llmPool.pending_tasks}
                </p>
              </div>
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-[11px] text-neutral-400">线程池利用率</span>
                <span
                  className={`text-[11px] font-medium ${
                    llmPool.utilization >= 80
                      ? 'text-alert-400'
                      : llmPool.utilization >= 50
                        ? 'text-warning-400'
                        : 'text-success-400'
                  }`}
                >
                  {llmPool.utilization.toFixed(1)}%
                </span>
              </div>
              <div className="h-2 bg-neutral-800 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all duration-500 ${
                    llmPool.utilization >= 80
                      ? 'bg-alert-500'
                      : llmPool.utilization >= 50
                        ? 'bg-warning-500'
                        : 'bg-success-500'
                  }`}
                  style={{ width: `${Math.min(100, llmPool.utilization)}%` }}
                />
              </div>
              {llmPool.pending_tasks > 0 && (
                <p className="text-[10px] text-warning-400 mt-1.5">
                  ⚠ 队列积压 {llmPool.pending_tasks} 个任务,可能影响 LLM 调用尾延迟
                </p>
              )}
            </div>
          </div>
        ) : (
          <p className="text-xs text-neutral-500 text-center py-4">暂无 LLM 线程池数据</p>
        )}
      </div>

      {/* F5: 图表区 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* LLM 调用延迟分布 */}
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center gap-2 mb-3">
            <Zap size={16} className="text-warning-400" />
            <h3 className="text-sm font-semibold text-neutral-200">LLM 调用延迟分布</h3>
            {promMetrics && (
              <span className="ml-auto text-[10px] text-neutral-500">
                P50: {formatLatency(promMetrics.llm_latency.p50_ms)} · P99: {formatLatency(promMetrics.llm_latency.p99_ms)}
              </span>
            )}
          </div>
          {llmLatencyData.length > 0 ? (
            <BarChart
              data={llmLatencyData}
              bars={[{ key: 'count', color: '#f59e0b', name: '调用数' }]}
              height={200}
              showLegend={false}
            />
          ) : (
            <p className="text-xs text-neutral-500 text-center py-8">暂无 LLM 延迟数据</p>
          )}
        </div>

        {/* Agent 执行次数排行 */}
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center gap-2 mb-3">
            <Bot size={16} className="text-purple-400" />
            <h3 className="text-sm font-semibold text-neutral-200">Agent 执行次数排行</h3>
          </div>
          {agentExecData.length > 0 ? (
            <ResponsiveContainer width="100%" height={200}>
              <ReBarChart data={agentExecData} layout="vertical" margin={{ top: 5, right: 20, left: 60, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#404040" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11 }} stroke="#737373" />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} stroke="#737373" width={60} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#171717',
                    border: '1px solid #404040',
                    borderRadius: '8px',
                    fontSize: '12px',
                    color: '#e5e5e5',
                  }}
                />
                <Bar dataKey="count" name="执行次数" radius={[0, 4, 4, 0]}>
                  {agentExecData.map((_, i) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Bar>
              </ReBarChart>
            </ResponsiveContainer>
          ) : (
            <p className="text-xs text-neutral-500 text-center py-8">暂无 Agent 执行数据</p>
          )}
        </div>

        {/* 工具调用 Top 10 */}
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center gap-2 mb-3">
            <Wrench size={16} className="text-info-400" />
            <h3 className="text-sm font-semibold text-neutral-200">工具调用 Top 10</h3>
            {promMetrics && (
              <span className="ml-auto text-[10px] text-neutral-500">
                错误率: {promMetrics.tool_calls.error_rate.toFixed(2)}%
              </span>
            )}
          </div>
          {toolCallData.length > 0 ? (
            <BarChart
              data={toolCallData}
              bars={[{ key: 'count', color: '#06b6d4', name: '调用次数' }]}
              height={200}
              showLegend={false}
            />
          ) : (
            <p className="text-xs text-neutral-500 text-center py-8">暂无工具调用数据</p>
          )}
        </div>

        {/* Supervisor 指标 */}
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center gap-2 mb-3">
            <RefreshCw size={16} className="text-orange-400" />
            <h3 className="text-sm font-semibold text-neutral-200">Supervisor 指标</h3>
          </div>
          {supervisorData.length > 0 ? (
            <BarChart
              data={supervisorData}
              bars={[{ key: 'count', color: '#f97316', name: '次数' }]}
              height={200}
              showLegend={false}
            />
          ) : (
            <p className="text-xs text-neutral-500 text-center py-8">暂无 Supervisor 数据</p>
          )}
        </div>
      </div>

      {/* Agent 性能排行 + 请求追踪 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center gap-2 mb-3">
            <BarChart3 size={16} className="text-brand-400" />
            <h3 className="text-sm font-semibold text-neutral-200">Agent 性能排行</h3>
          </div>
          {agentStats.length === 0 ? (
            <p className="text-xs text-neutral-500 text-center py-8">暂无数据</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-neutral-800">
                    <th className="text-left py-2 px-3 text-neutral-400 font-medium">Agent</th>
                    <th className="text-center py-2 px-3 text-neutral-400 font-medium">调用</th>
                    <th className="text-center py-2 px-3 text-neutral-400 font-medium">错误</th>
                    <th className="text-right py-2 px-3 text-neutral-400 font-medium">平均延迟</th>
                  </tr>
                </thead>
                <tbody>
                  {agentStats.map((ag, i) => {
                    const Icon = agentIconMap[ag.name] || Bot;
                    return (
                      <tr key={ag.name} className="border-b border-neutral-800/50">
                        <td className="py-2 px-3">
                          <div className="flex items-center gap-2">
                            <span className="text-neutral-600 w-4">{i + 1}</span>
                            <Icon size={14} className="text-neutral-500" />
                            <span className="text-neutral-300">{ag.name}</span>
                          </div>
                        </td>
                        <td className="text-center py-2 px-3 text-neutral-300">{ag.count}</td>
                        <td className="text-center py-2 px-3">
                          <span className={ag.errors > 0 ? 'text-red-400' : 'text-neutral-500'}>{ag.errors}</span>
                        </td>
                        <td className="text-right py-2 px-3 text-neutral-300">{formatLatency(ag.avg_latency_ms)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Eye size={16} className="text-purple-400" />
              <h3 className="text-sm font-semibold text-neutral-200">请求追踪</h3>
            </div>
            <div className="flex items-center gap-2">
              {filterAgent && (
                <button
                  onClick={() => setFilterAgent('')}
                  className="flex items-center gap-1 px-2 py-1 bg-brand-500/15 text-brand-400 text-[10px] rounded"
                >
                  {filterAgent} ×
                </button>
              )}
            </div>
          </div>
          <div className="space-y-2 mb-3">
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-neutral-500" />
              <input
                type="text"
                value={searchTrace}
                onChange={(e) => setSearchTrace(e.target.value)}
                placeholder="搜索用户输入..."
                className="w-full pl-8 pr-3 py-2 text-xs bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-1 focus:ring-brand-500/30"
              />
            </div>
            <div className="flex flex-wrap gap-1">
              {uniqueAgents.slice(0, 5).map((agent) => (
                <button
                  key={agent}
                  onClick={() => setFilterAgent(filterAgent === agent ? '' : agent)}
                  className={`px-2 py-1 text-[10px] rounded-full transition-colors ${
                    filterAgent === agent
                      ? 'bg-brand-600 text-white'
                      : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'
                  }`}
                >
                  {agent}
                </button>
              ))}
            </div>
          </div>
          {filteredTraces.length === 0 ? (
            <p className="text-xs text-neutral-500 text-center py-8">暂无追踪数据</p>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto" style={{ contain: 'layout' }}>
              {filteredTraces.slice(0, 50).map((trace, idx) => (
                <motion.div
                  key={trace.trace_id}
                  initial={{ opacity: 0, y: 5 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: Math.min(idx * 0.02, 0.3) }}
                  className={`p-3 rounded-lg border text-xs ${
                    trace.error
                      ? 'border-red-500/30 bg-red-500/5'
                      : 'border-neutral-800 hover:border-neutral-700 bg-neutral-800/30'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-2">
                      <span className="text-neutral-500 font-mono text-[10px]">{trace.trace_id.slice(0, 8)}</span>
                      <span className="text-neutral-300">{trace.agent_name}</span>
                    </div>
                    <span className={trace.error ? 'text-red-400' : 'text-green-400'}>
                      {formatLatency(trace.latency_ms)}
                    </span>
                  </div>
                  <p className="text-neutral-400 truncate">{trace.user_input}</p>
                  {trace.error && (
                    <p className="text-red-400 mt-1 font-mono text-[10px]">{trace.error}</p>
                  )}
                </motion.div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

