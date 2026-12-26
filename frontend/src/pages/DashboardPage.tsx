import { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import {
  Users, Shield, BookOpen, Activity, Zap, AlertTriangle, Clock,
  Sparkles, CheckCircle, XCircle, Search, ClipboardList, UserCheck,
  BarChart3, MessageCircle, Reply, DollarSign,
} from 'lucide-react';
import { agentsAPI, eventsAPI, guardrailsAPI, knowledgeBaseAPI, collaborationAPI, dashboardAPI, operationsTasksAPI } from '../services/api';
import { Link } from 'react-router-dom';
import type { EventLog, DashboardMetrics, GuardStats, Agent, CollaborationSession } from '../types';
import { useInbox } from '../store/inbox';
import { errorText, runLabels } from '../services/runs';
import StatCard from '../components/StatCard';

const eventIcons: Record<string, typeof Activity> = {
  comment_scraped: Activity,
  ai_reply_generated: Zap,
  ad_optimization: BarChart3,
  inventory_alert: AlertTriangle,
  content_generated: Sparkles,
};

type OperationsTask = { id: number; category: string; object_id: string; title: string; reason: string; priority: string; status: string; assignee?: string; recommended_action?: string; run_id?: string; evidence?: Record<string, unknown> };

export default function DashboardPage() {
  const [metrics, setMetrics] = useState<DashboardMetrics>({} as DashboardMetrics);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [events, setEvents] = useState<EventLog[]>([]);
  const inbox = useInbox(s => s.data);
  const inboxError = useInbox(s => s.error);
  const [sources, setSources] = useState<Record<string, { error?: string; updatedAt?: number }>>({});
  const [claimError, setClaimError] = useState('');
  const [claimBusy, setClaimBusy] = useState<number | null>(null);
  const refreshRef = useRef<() => Promise<void>>(async () => {});
  const [guardStats, setGuardStats] = useState<GuardStats>({} as GuardStats);
  const [kbDocs, setKbDocs] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(true);
  const [collabInput, setCollabInput] = useState('');
  const [collabLoading, setCollabLoading] = useState(false);
  const [collabResult, setCollabResult] = useState<CollaborationSession | null>(null);
  const [eventFilter, setEventFilter] = useState('');
  const [operationsTasks, setOperationsTasks] = useState<OperationsTask[]>([]);

  useEffect(() => {
    let active = true, pending = false;
    const fetchData = async () => {
      if (pending || !active) return;
      pending = true;
      const reads = [
        { name: '业务指标', read: () => dashboardAPI.getMetrics().then(value => () => setMetrics(value)) },
        { name: 'AI 助手', read: () => agentsAPI.getAll().then(value => () => setAgents(Array.isArray(value) ? value : (value as { data?: Agent[]; agents?: Agent[] }).data || (value as { agents?: Agent[] }).agents || [])) },
        { name: '活动记录', read: () => eventsAPI.getHistory('', 15).then(value => () => setEvents(value)) },
        { name: '安全护栏', read: () => guardrailsAPI.getStats().then(value => () => setGuardStats(value)) },
        { name: '知识库', read: () => knowledgeBaseAPI.getAll().then(value => () => setKbDocs(value.documents || [])) },
        { name: '今日待办', read: () => operationsTasksAPI.list().then(value => () => setOperationsTasks(value.data || [])) },
      ];
      const results = await Promise.allSettled(reads.map(source => source.read()));
      if (active) {
        const updates: Record<string, { error?: string; updatedAt?: number }> = {};
        results.forEach((result, i) => {
          if (result.status === 'fulfilled') { result.value(); updates[reads[i].name] = { updatedAt: Date.now() }; }
          else updates[reads[i].name] = { error: errorText(result.reason) };
        });
        setSources(previous => Object.fromEntries(Object.entries(updates).map(([name, value]) => [name, value.error ? { ...previous[name], ...value } : value])));
        setLoading(false);
      }
      pending = false;
    };
    refreshRef.current = fetchData;
    void fetchData();
    const onVisible = () => { if (!document.hidden) void fetchData(); };
    const interval = setInterval(onVisible, 30000);
    document.addEventListener('visibilitychange', onVisible);
    return () => { active = false; clearInterval(interval); document.removeEventListener('visibilitychange', onVisible); };
  }, []);

  const handleCollaboration = async () => {
    if (!collabInput.trim()) return;
    setCollabLoading(true);
    try {
      const result = await collaborationAPI.execute(collabInput);
      if (result.success) {
        setCollabResult(result.data as CollaborationSession);
      }
    } catch (error) {
      console.error('Collaboration failed:', error);
    } finally {
      setCollabLoading(false);
    }
  };

  const formatRelativeTime = (ts: number) => {
    if (!ts) return '';
    const diff = Date.now() / 1000 - ts;
    if (diff < 60) return `${Math.floor(diff)}秒前`;
    if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`;
    return `${Math.floor(diff / 3600)}小时前`;
  };

  const filteredEvents = eventFilter
    ? events.filter(e => e.event_type.toLowerCase().includes(eventFilter.toLowerCase()))
    : events;

  const categories = [...new Set(kbDocs.map((d: Record<string, unknown>) => (d.category as string) || 'general'))];

  const claimTask = async (task: OperationsTask) => {
    if (claimBusy !== null) return;
    setClaimBusy(task.id); setClaimError('');
    try {
      const result = await operationsTasksAPI.update(task.id, { status: 'in_progress', assignee: '当前运营人员' });
      setOperationsTasks(items => items.map(item => item.id === task.id ? result.data : item));
    } catch (e) { setClaimError(errorText(e)); }
    finally { setClaimBusy(null); }
  };
  const sourceNote = (name: string) => <p className={`text-xs mt-1 ${sources[name]?.error ? 'text-warning-300' : 'text-neutral-500'}`}>
    {sources[name]?.error ? sources[name]?.updatedAt ? '读取失败，保留上次数据 · ' : '数据暂不可用 · ' : '更新于 '}
    {sources[name]?.updatedAt ? new Date(sources[name].updatedAt!).toLocaleTimeString('zh-CN') : '尚未成功读取'}
  </p>;

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4 animate-pulse">
              <div className="h-3 w-16 bg-neutral-800 rounded mb-2" />
              <div className="h-6 w-12 bg-neutral-800 rounded" />
            </div>
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 h-64 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
          <div className="h-64 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-neutral-200">业务总览</h2>
          <p className="text-xs text-neutral-500 mt-0.5">实时监控系统状态与 AI Agent 运行情况</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="flex items-center gap-1.5 text-xs text-neutral-400">
            {Object.values(sources).some(source => source.error) ? '部分数据读取失败' : '数据已更新'}
          </span>
        </div>
      </div>

      {Object.values(sources).some(source => source.error) && <div role="alert" className="text-xs text-warning-300 rounded-lg border border-warning-500/30 p-3">
        {Object.entries(sources).filter(([, source]) => source.error).map(([name, source]) => <p key={name}>{name}：{source.error}{source.updatedAt ? '（保留上次数据）' : '（暂不可用）'}</p>)}
        <button className="underline mt-2" onClick={() => void refreshRef.current()}>重试读取</button>
      </div>}
      {sourceNote('业务指标')}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="待处理评论" value={metrics.pendingComments ?? '—'} icon={MessageCircle} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="自动回复率" value={metrics.autoReplyRate == null ? '—' : `${metrics.autoReplyRate}%`} icon={Reply} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="活跃会话" value={metrics.activeSessions ?? '—'} icon={Users} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="广告花费" value={metrics.adSpend == null ? '—' : `$${metrics.adSpend.toFixed(0)}`} icon={DollarSign} color="text-warning-400" bgColor="bg-warning-500/15" />
      </div>

      <section className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2"><ClipboardList size={17} className="text-brand-400" /><h3 className="text-sm font-semibold text-neutral-200">今日待办</h3></div>
          <span className="text-xs text-neutral-500">{sources['今日待办']?.updatedAt ? `${operationsTasks.length} 个活动事项` : '暂不可用'}</span>
        </div>
        {sourceNote('今日待办')}
        {claimError && <p role="alert" className="text-xs text-danger-400">{claimError}</p>}
        {operationsTasks.length === 0 ? <p className="text-sm text-neutral-500 py-3">{sources['今日待办']?.updatedAt ? '暂无待办。预警扫描发现异常后会在这里持续跟踪。' : '待办数据尚未成功读取。'}</p> : (
          <div className="space-y-2">
            {operationsTasks.slice(0, 5).map((task) => {
              const destination = task.category === 'inventory' ? '/supply-chain' : task.category === 'ad' ? '/ad-optimization' : '/comments';
              return <div key={task.id} className="flex flex-wrap items-center gap-3 rounded-lg bg-neutral-950/50 px-3 py-2">
                <span className={`text-[10px] px-1.5 py-0.5 rounded ${task.priority === 'critical' ? 'bg-red-500/15 text-red-300' : task.priority === 'high' ? 'bg-orange-500/15 text-orange-300' : 'bg-yellow-500/15 text-yellow-300'}`}>{task.priority}</span>
                <div className="min-w-0 flex-1"><p className="text-sm text-neutral-200">{task.title}</p><p className="text-xs text-neutral-500 truncate">{task.reason}</p></div>
                <Link to={destination} className="text-xs text-brand-400 hover:text-brand-300">查看对象</Link>
                {task.run_id && <Link to={`/tasks/${task.run_id}`} className="text-xs text-brand-400 hover:text-brand-300">查看补货提案</Link>}
                {task.status === 'open' ? <button disabled={claimBusy !== null} onClick={() => void claimTask(task)} className="flex items-center gap-1 text-xs text-success-400 hover:text-success-300"><UserCheck size={13} />领取</button> : <span className="text-xs text-neutral-500">{task.assignee || '处理中'}</span>}
              </div>;
            })}
          </div>
        )}
      </section>

      <section className="rounded-xl border border-warning-500/30 bg-warning-500/5 p-4 space-y-2">
        <Link to="/inbox" className="text-sm font-semibold text-warning-200">待我处理 {inbox && !inboxError && !inbox.errors.length && !inbox.truncated ? `(${inbox.total})` : '· 待读取完整数据'} →</Link>
        {(inboxError || inbox?.errors.length || inbox?.truncated) && <p className="text-xs text-warning-300">部分队列尚未读取完整，请到待我处理页重试。</p>}
        {inbox?.data.slice(0, 3).map(item => <Link key={item.id} to={item.href} className="block text-xs text-neutral-300 rounded-lg bg-neutral-900 p-3">{runLabels[item.status]} · {item.title}</Link>)}
        {inbox && !inbox.data.length && !inboxError && !inbox.errors.length && <p className="text-xs text-neutral-400">暂无待处理事项</p>}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-neutral-200">AI Agent 状态</h3>
            <span className="text-xs text-neutral-500">{sources['AI 助手']?.updatedAt ? `${agents.filter((a: Agent) => a.enabled).length} 个已启用` : '暂不可用'}</span>
          </div>
          {sourceNote('AI 助手')}
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {agents.length === 0 ? (
              <div className="col-span-full text-center py-8 text-neutral-500 text-sm">{sources['AI 助手']?.updatedAt ? '暂无已配置的助手' : '助手状态暂不可用'}</div>
            ) : (
              agents.map((agent: Agent) => (
                <div
                  key={agent.id}
                  className="p-3 rounded-xl border border-neutral-800 hover:border-brand-500/30 transition-colors"
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-sm font-medium text-neutral-200 truncate">{agent.name}</span>
                    <span className={`w-2 h-2 rounded-full ${agent.status === 'running' ? 'bg-success-500' : 'bg-neutral-600'}`} />
                  </div>
                  <p className="text-xs text-neutral-400 truncate">{agent.description}</p>
                  <div className="flex items-center gap-2 mt-2 text-xs text-neutral-500">
                    <span>{agent.stats?.totalActions ?? "—"} 次操作</span>
                    <span>·</span>
                    <span className="text-success-400">{agent.stats?.successRate == null ? "成功率暂无数据" : `${agent.stats.successRate}% 成功率`}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
            <div className="flex items-center gap-2 mb-3">
              <Shield size={16} className="text-warning-400" />
              <h3 className="text-sm font-semibold text-neutral-200">安全护栏</h3>{sourceNote('安全护栏')}
            </div>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-neutral-400">总检测次数</span>
                <span className="text-neutral-200">{guardStats.total_checks ?? '—'}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-neutral-400">拦截次数</span>
                <span className="text-red-400">{guardStats.blocks ?? '—'}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-neutral-400">通过率</span>
                <span className="text-green-400">{guardStats.pass_rate == null || !guardStats.total_checks ? '—' : `${(guardStats.pass_rate * 100).toFixed(1)}%`}</span>
              </div>
            </div>
          </div>

          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
            <div className="flex items-center gap-2 mb-3">
              <BookOpen size={16} className="text-info-400" />
              <h3 className="text-sm font-semibold text-neutral-200">知识库</h3>{sourceNote('知识库')}
            </div>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-neutral-400">文档总数</span>
                <span className="text-neutral-200">{sources['知识库']?.updatedAt ? kbDocs.length : '—'}</span>
              </div>
              {categories.length > 0 && (
                <div className="flex flex-wrap gap-1 mt-2">
                  {categories.map((cat: string) => (
                    <span key={cat} className="px-2 py-0.5 bg-info-500/10 text-info-400 rounded-full text-[10px]">
                      {cat}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Activity size={16} className="text-purple-400" />
              <h3 className="text-sm font-semibold text-neutral-200">近期活动流</h3>
            </div>
            <div className="flex items-center gap-2">
              <Search size={14} className="text-neutral-500" />
              <input
                type="text"
                value={eventFilter}
                onChange={(e) => setEventFilter(e.target.value)}
                placeholder="筛选事件..."
                className="w-32 px-2 py-1 text-xs bg-neutral-800 border border-neutral-700 rounded focus:outline-none focus:ring-1 focus:ring-brand-500/30"
              />
            </div>
          </div>
          {filteredEvents.length === 0 ? (
            <div className="text-center py-8 text-neutral-500 text-xs">{sources['活动记录']?.updatedAt ? '暂无活动记录' : '活动记录暂不可用'}</div>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto">
              {filteredEvents.map((event, idx) => {
                const Icon = eventIcons[event.event_type] || Activity;
                return (
                  <motion.div
                    key={event.id || idx}
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: idx * 0.03 }}
                    className="flex items-center gap-3 p-2 rounded-lg hover:bg-neutral-800/50 transition-colors"
                  >
                    <div className="p-1.5 bg-neutral-800 rounded text-neutral-400 flex-shrink-0">
                      <Icon size={14} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-xs text-neutral-300 truncate">
                        <span className="text-neutral-500 font-medium">{event.event_type}</span>
                        {event.source && <span className="text-neutral-600 ml-1">· {event.source}</span>}
                      </p>
                    </div>
                    <span className="text-[10px] text-neutral-500 flex-shrink-0">{formatRelativeTime(event.timestamp)}</span>
                  </motion.div>
                );
              })}
            </div>
          )}
        </div>

        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center gap-2 mb-3">
            <Users size={16} className="text-brand-400" />
            <h3 className="text-sm font-semibold text-neutral-200">多 Agent 协作</h3>
          </div>
          <p className="text-xs text-neutral-400 mb-3">输入复杂任务，系统将自动分解并分配给专业 Agent 协作完成</p>
          <div className="flex gap-2 mb-3">
            <input
              type="text"
              value={collabInput}
              onChange={(e) => setCollabInput(e.target.value)}
              placeholder="描述你的任务，例如：分析竞品并优化广告策略..."
              className="flex-1 px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              onKeyDown={(e) => e.key === 'Enter' && handleCollaboration()}
            />
            <button
              onClick={handleCollaboration}
              disabled={!collabInput.trim() || collabLoading}
              className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-1.5"
            >
              {collabLoading ? (
                <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              ) : (
                <Sparkles size={14} />
              )}
              执行
            </button>
          </div>
          {collabResult && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="mt-3 p-3 bg-neutral-800/50 rounded-lg space-y-2"
            >
              <p className="text-xs text-neutral-300">{collabResult.summary}</p>
              {collabResult.subtask_results && collabResult.subtask_results.length > 0 && (
                <div className="space-y-1">
                  {collabResult.subtask_results.map((st, i: number) => (
                    <div key={i} className="flex items-center gap-2 text-xs">
                      {st.status === 'completed' ? (
                        <CheckCircle size={12} className="text-green-400" />
                      ) : st.status === 'failed' ? (
                        <XCircle size={12} className="text-red-400" />
                      ) : (
                        <Clock size={12} className="text-yellow-400" />
                      )}
                      <span className="text-neutral-400">{st.agent}</span>
                      <span className="text-neutral-300 flex-1">{st.description}</span>
                    </div>
                  ))}
                </div>
              )}
              {collabResult.duration_ms && (
                <p className="text-[10px] text-neutral-500">耗时: {Math.round(collabResult.duration_ms)}ms</p>
              )}
            </motion.div>
          )}
        </div>
      </div>
    </div>
  );
}
