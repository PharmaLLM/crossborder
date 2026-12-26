import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  Brain, Users, Clock, Box, Wrench, GitBranch, RefreshCw, Loader2,
  Layers, Sparkles, Search, CheckCircle2, XCircle,
} from 'lucide-react';
import { memoryAPI } from '../services/api';
import { useAppStore } from '../store';
import type {
  MemoryStats,
  UserProfileDetail,
  EpisodicMemoryEntry,
  EntityMemoryEntry,
  ProceduralApproach,
  SessionHandoffEntry,
} from '../types';

type TabKey = 'profiles' | 'episodes' | 'entities' | 'procedural' | 'handoffs';

const TABS: Array<{ key: TabKey; label: string; icon: typeof Users }> = [
  { key: 'profiles', label: '用户画像', icon: Users },
  { key: 'episodes', label: '情景记忆', icon: Clock },
  { key: 'entities', label: '实体记忆', icon: Box },
  { key: 'procedural', label: '程序性记忆', icon: Wrench },
  { key: 'handoffs', label: '会话交接', icon: GitBranch },
];

export default function MemoryPage() {
  const [stats, setStats] = useState<MemoryStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<TabKey>('profiles');
  const [consolidating, setConsolidating] = useState(false);
  const addToast = useAppStore((s) => s.addToast);

  const loadStats = useCallback(async () => {
    try {
      const res = await memoryAPI.getStats();
      if (res?.success && res.data) setStats(res.data);
    } catch (err) {
      console.error('Memory stats failed:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  const handleConsolidate = async () => {
    setConsolidating(true);
    try {
      const res = await memoryAPI.consolidate();
      if (res?.success) {
        addToast({
          type: 'action',
          title: '记忆固化完成',
          message: res.message || `共处理 ${res.data?.consolidated_count ?? 0} 条记忆`,
        });
        await loadStats();
      } else {
        addToast({ type: 'alert', title: '固化失败', message: res?.error || '请稍后重试' });
      }
    } catch (err) {
      console.error('Consolidate failed:', err);
      addToast({ type: 'alert', title: '固化失败', message: '网络错误' });
    } finally {
      setConsolidating(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-10 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[...Array(7)].map((_, i) => (
            <div key={i} className="h-20 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
          ))}
        </div>
        <div className="h-96 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
      </div>
    );
  }

  const statCards: Array<{ label: string; value: number; icon: typeof Users; color: string }> = [
    { label: '工作记忆消息', value: stats?.working_memory_messages ?? 0, icon: Layers, color: 'text-brand-400' },
    { label: '情景记忆条目', value: stats?.episodic_memory_count ?? 0, icon: Clock, color: 'text-info-400' },
    { label: '情景向量索引', value: stats?.episodic_vec_count ?? 0, icon: Sparkles, color: 'text-purple-400' },
    { label: '用户画像数', value: stats?.user_profile_count ?? 0, icon: Users, color: 'text-success-400' },
    { label: '实体记忆数', value: stats?.entity_memory_count ?? 0, icon: Box, color: 'text-warning-400' },
    { label: '程序性记忆', value: stats?.procedural_memory_count ?? 0, icon: Wrench, color: 'text-pink-400' },
    { label: '会话交接', value: stats?.session_handoff_count ?? 0, icon: GitBranch, color: 'text-cyan-400' },
  ];

  return (
    <div className="space-y-6">
      {/* 顶部标题 + 操作 */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100 flex items-center gap-2">
            <Brain size={20} className="text-brand-400" />
            记忆系统浏览器
          </h1>
          <p className="text-sm text-neutral-400 mt-1">
            4 层记忆架构 · Working / Episodic / Semantic / Procedural · 跨会话交接
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={loadStats}
            className="flex items-center gap-2 px-3 py-2 bg-neutral-800 text-neutral-300 text-xs font-medium rounded-lg hover:bg-neutral-700 transition-colors"
          >
            <RefreshCw size={14} />
            刷新
          </button>
          <button
            onClick={handleConsolidate}
            disabled={consolidating}
            className="flex items-center gap-2 px-3 py-2 bg-brand-500 text-white text-xs font-medium rounded-lg hover:bg-brand-600 disabled:opacity-50 transition-colors"
          >
            {consolidating ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
            触发固化
          </button>
        </div>
      </div>

      {/* 统计卡片 */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4"
            >
              <div className="flex items-center justify-between">
                <p className="text-[11px] text-neutral-400 leading-tight">{card.label}</p>
                <Icon size={14} className={card.color} />
              </div>
              <p className="text-xl font-semibold text-neutral-100 mt-1">{card.value}</p>
            </div>
          );
        })}
      </div>

      {/* Tab 切换 */}
      <div className="flex flex-wrap gap-2 border-b border-neutral-800">
        {TABS.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`flex items-center gap-2 px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                active
                  ? 'border-brand-500 text-brand-400'
                  : 'border-transparent text-neutral-400 hover:text-neutral-200'
              }`}
            >
              <Icon size={14} />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Tab 内容 */}
      <motion.div
        key={activeTab}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.15 }}
      >
        {activeTab === 'profiles' && <ProfilesTab />}
        {activeTab === 'episodes' && <EpisodesTab />}
        {activeTab === 'entities' && <EntitiesTab />}
        {activeTab === 'procedural' && <ProceduralTab />}
        {activeTab === 'handoffs' && <HandoffsTab />}
      </motion.div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 通用空状态
// ---------------------------------------------------------------------------
function EmptyState({ message }: { message: string }) {
  return (
    <div className="bg-neutral-900/80 rounded-xl border border-neutral-800 p-12 text-center">
      <Search size={36} className="text-neutral-700 mx-auto mb-3" />
      <p className="text-sm text-neutral-400">{message}</p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 通用加载状态
// ---------------------------------------------------------------------------
function TableLoading() {
  return (
    <div className="bg-neutral-900/80 rounded-xl border border-neutral-800 p-4 space-y-2">
      {[...Array(5)].map((_, i) => (
        <div key={i} className="h-10 bg-neutral-800/60 rounded animate-pulse" />
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// 1. 用户画像 Tab
// ---------------------------------------------------------------------------
function ProfilesTab() {
  const [data, setData] = useState<UserProfileDetail[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await memoryAPI.listProfiles(50, 0);
        if (res?.success && res.data) setData(res.data);
      } catch (err) {
        console.error('Profiles load failed:', err);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading) return <TableLoading />;
  if (!data.length) return <EmptyState message="暂无用户画像数据" />;

  const formatArr = (v: unknown): string => {
    if (Array.isArray(v)) return v.join(', ');
    if (typeof v === 'string') return v;
    return '-';
  };

  return (
    <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-neutral-800/60 text-neutral-400">
            <tr>
              <th className="px-3 py-2 text-left">User ID</th>
              <th className="px-3 py-2 text-left">交互次数</th>
              <th className="px-3 py-2 text-left">会话数</th>
              <th className="px-3 py-2 text-left">语言</th>
              <th className="px-3 py-2 text-left">预算区间</th>
              <th className="px-3 py-2 text-left">偏好平台</th>
              <th className="px-3 py-2 text-left">常用品类</th>
              <th className="px-3 py-2 text-left">最近交互</th>
            </tr>
          </thead>
          <tbody>
            {data.map((row, i) => (
              <tr key={row.user_id ?? i} className="border-t border-neutral-800 hover:bg-neutral-800/30">
                <td className="px-3 py-2 text-neutral-200 font-mono">{row.user_id ?? '-'}</td>
                <td className="px-3 py-2 text-neutral-300">{row.interaction_count ?? 0}</td>
                <td className="px-3 py-2 text-neutral-300">{row.total_sessions ?? 0}</td>
                <td className="px-3 py-2 text-neutral-300">{row.language ?? '-'}</td>
                <td className="px-3 py-2 text-neutral-300">{row.budget_range ?? '-'}</td>
                <td className="px-3 py-2 text-neutral-300">{formatArr(row.preferred_platforms)}</td>
                <td className="px-3 py-2 text-neutral-300">{formatArr(row.categories)}</td>
                <td className="px-3 py-2 text-neutral-400">{row.last_interaction_at ?? '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 2. 情景记忆 Tab
// ---------------------------------------------------------------------------
function EpisodesTab() {
  const [data, setData] = useState<EpisodicMemoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [userId, setUserId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await memoryAPI.listEpisodes(userId.trim(), 50, 0);
      if (res?.success && res.data) setData(res.data);
    } catch (err) {
      console.error('Episodes load failed:', err);
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <TableLoading />;
  if (!data.length) return <EmptyState message={userId.trim() ? `未找到用户 ${userId.trim()} 的情景记忆` : '暂无情景记忆数据'} />;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <input
          type="text"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          placeholder="按 user_id 过滤(留空查看全部)"
          className="flex-1 max-w-xs px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-xs focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
        />
        <button onClick={load} className="px-3 py-2 bg-neutral-800 text-neutral-300 text-xs rounded-lg hover:bg-neutral-700">
          <Search size={12} />
        </button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {data.map((ep, i) => (
          <div key={i} className="bg-neutral-900/80 rounded-xl border border-neutral-800 p-3">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-brand-400 font-mono">{ep.intent || '未分类'}</span>
              <span className="text-[10px] text-neutral-500">{ep.created_at_fmt ?? '-'}</span>
            </div>
            <p className="text-xs text-neutral-300 mb-1 line-clamp-2">
              <span className="text-neutral-500">Q:</span> {ep.query || '-'}
            </p>
            <p className="text-xs text-neutral-400 line-clamp-2">
              <span className="text-neutral-500">A:</span> {ep.response_summary || '-'}
            </p>
            <div className="mt-2 flex items-center gap-2 text-[10px] text-neutral-600">
              <span className="font-mono">{ep.user_id}</span>
              <span>·</span>
              <span className="font-mono truncate">{ep.session_id}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 3. 实体记忆 Tab
// ---------------------------------------------------------------------------
function EntitiesTab() {
  const [data, setData] = useState<EntityMemoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [userId, setUserId] = useState('');
  const [entityType, setEntityType] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await memoryAPI.listEntities(userId.trim(), entityType.trim(), 50, 0);
      if (res?.success && res.data) setData(res.data);
    } catch (err) {
      console.error('Entities load failed:', err);
    } finally {
      setLoading(false);
    }
  }, [userId, entityType]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <TableLoading />;
  if (!data.length) return <EmptyState message="暂无实体记忆数据" />;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="text"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          placeholder="user_id 过滤"
          className="px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-xs focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
        />
        <input
          type="text"
          value={entityType}
          onChange={(e) => setEntityType(e.target.value)}
          placeholder="entity_type 过滤(如 product/order)"
          className="px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-xs focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
        />
        <button onClick={load} className="px-3 py-2 bg-neutral-800 text-neutral-300 text-xs rounded-lg hover:bg-neutral-700">
          <Search size={12} />
        </button>
      </div>
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-neutral-800/60 text-neutral-400">
              <tr>
                <th className="px-3 py-2 text-left">User ID</th>
                <th className="px-3 py-2 text-left">类型</th>
                <th className="px-3 py-2 text-left">ID</th>
                <th className="px-3 py-2 text-left">名称</th>
                <th className="px-3 py-2 text-left">摘要</th>
                <th className="px-3 py-2 text-left">创建时间</th>
              </tr>
            </thead>
            <tbody>
              {data.map((row, i) => (
                <tr key={i} className="border-t border-neutral-800 hover:bg-neutral-800/30">
                  <td className="px-3 py-2 text-neutral-300 font-mono">{row.user_id ?? '-'}</td>
                  <td className="px-3 py-2">
                    <span className="px-2 py-0.5 bg-purple-500/10 text-purple-400 rounded text-[10px]">
                      {row.entity_type ?? '-'}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-neutral-200 font-mono">{row.entity_id ?? '-'}</td>
                  <td className="px-3 py-2 text-neutral-300">{row.entity_name ?? '-'}</td>
                  <td className="px-3 py-2 text-neutral-400 max-w-md truncate">{row.summary ?? '-'}</td>
                  <td className="px-3 py-2 text-neutral-500">{row.created_at_fmt ?? '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 4. 程序性记忆 Tab
// ---------------------------------------------------------------------------
function ProceduralTab() {
  const [data, setData] = useState<ProceduralApproach[]>([]);
  const [loading, setLoading] = useState(true);
  const [agentName, setAgentName] = useState('');
  const [successOnly, setSuccessOnly] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await memoryAPI.listProcedural(agentName.trim(), successOnly, 50, 0);
      if (res?.success && res.data) {
        // 后端返回字段为 result_summary / approach, 映射到 ProceduralApproach
        setData(res.data as ProceduralApproach[]);
      }
    } catch (err) {
      console.error('Procedural load failed:', err);
    } finally {
      setLoading(false);
    }
  }, [agentName, successOnly]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <TableLoading />;
  if (!data.length) return <EmptyState message="暂无程序性记忆(Agent 经验库为空)" />;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="text"
          value={agentName}
          onChange={(e) => setAgentName(e.target.value)}
          placeholder="按 agent_name 过滤"
          className="px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-xs focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
        />
        <label className="flex items-center gap-1 text-xs text-neutral-400">
          <input
            type="checkbox"
            checked={successOnly}
            onChange={(e) => setSuccessOnly(e.target.checked)}
            className="rounded border-neutral-700 bg-neutral-800"
          />
          仅成功
        </label>
        <button onClick={load} className="px-3 py-2 bg-neutral-800 text-neutral-300 text-xs rounded-lg hover:bg-neutral-700">
          <Search size={12} />
        </button>
      </div>
      <div className="grid grid-cols-1 gap-3">
        {data.map((item, i) => {
          const success = (item as Record<string, unknown>).success;
          const resultSummary = (item as Record<string, unknown>).result_summary ?? item.result;
          const createdFmt = (item as Record<string, unknown>).created_at_fmt;
          return (
            <div key={i} className="bg-neutral-900/80 rounded-xl border border-neutral-800 p-3">
              <div className="flex items-center gap-2 mb-2">
                {success ? (
                  <CheckCircle2 size={14} className="text-success-400" />
                ) : (
                  <XCircle size={14} className="text-alert-400" />
                )}
                <span className="text-xs text-brand-400 font-mono">{item.agent_name ?? '-'}</span>
                <span className="text-[10px] text-neutral-500">·</span>
                <span className="text-xs text-neutral-300">{item.task_type ?? '-'}</span>
                <span className="text-[10px] text-neutral-500 ml-auto">{String(createdFmt ?? '-')}</span>
              </div>
              <p className="text-xs text-neutral-300 mb-1">
                <span className="text-neutral-500">方法:</span> {item.approach ?? '-'}
              </p>
              <p className="text-xs text-neutral-400">
                <span className="text-neutral-500">结果:</span> {String(resultSummary ?? '-')}
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 5. 会话交接 Tab
// ---------------------------------------------------------------------------
function HandoffsTab() {
  const [data, setData] = useState<SessionHandoffEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [userId, setUserId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await memoryAPI.listHandoffs(userId.trim(), 50, 0);
      if (res?.success && res.data) setData(res.data);
    } catch (err) {
      console.error('Handoffs load failed:', err);
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <TableLoading />;
  if (!data.length) return <EmptyState message="暂无会话交接记录" />;

  const formatList = (v: unknown): string[] => {
    if (Array.isArray(v)) return v.map(String);
    if (typeof v === 'string' && v) {
      try {
        const parsed = JSON.parse(v);
        return Array.isArray(parsed) ? parsed.map(String) : [v];
      } catch {
        return [v];
      }
    }
    return [];
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <input
          type="text"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          placeholder="按 user_id 过滤"
          className="flex-1 max-w-xs px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-xs focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
        />
        <button onClick={load} className="px-3 py-2 bg-neutral-800 text-neutral-300 text-xs rounded-lg hover:bg-neutral-700">
          <Search size={12} />
        </button>
      </div>
      <div className="space-y-3">
        {data.map((row, i) => {
          const decisions = formatList(row.decisions);
          const pending = formatList(row.pending_tasks);
          return (
            <div key={i} className="bg-neutral-900/80 rounded-xl border border-neutral-800 p-4">
              <div className="flex items-center gap-2 mb-3">
                <GitBranch size={14} className="text-cyan-400" />
                <span className="text-xs text-neutral-300 font-mono">{row.user_id ?? '-'}</span>
                <span className="text-[10px] text-neutral-500">·</span>
                <span className="text-xs text-neutral-400">
                  {row.from_session ?? '?'} → {row.to_session ?? '?'}
                </span>
                <span className="text-[10px] text-neutral-500 ml-auto">{row.created_at_fmt ?? '-'}</span>
              </div>
              {row.summary && (
                <p className="text-xs text-neutral-300 mb-3 bg-neutral-800/40 p-2 rounded">
                  <span className="text-neutral-500">摘要:</span> {row.summary}
                </p>
              )}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <p className="text-[10px] text-neutral-500 uppercase mb-1">关键决策</p>
                  {decisions.length > 0 ? (
                    <ul className="text-xs text-neutral-300 space-y-1">
                      {decisions.map((d, j) => (
                        <li key={j} className="flex gap-1">
                          <span className="text-success-400">•</span>
                          <span>{d}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-neutral-600">无</p>
                  )}
                </div>
                <div>
                  <p className="text-[10px] text-neutral-500 uppercase mb-1">待办任务</p>
                  {pending.length > 0 ? (
                    <ul className="text-xs text-neutral-300 space-y-1">
                      {pending.map((t, j) => (
                        <li key={j} className="flex gap-1">
                          <span className="text-warning-400">•</span>
                          <span>{t}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-neutral-600">无</p>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}