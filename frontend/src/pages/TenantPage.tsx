import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  Building2, Users, Activity, Loader2, RefreshCw, Plus, ChevronDown, Crown,
} from 'lucide-react';
import { tenantAPI } from '../services/api';
import { useAppStore } from '../store';
import type { Tenant, TenantMember, TenantUsage } from '../types';

const PLAN_CONFIG: Record<string, { label: string; color: string }> = {
  free: { label: '免费版', color: 'text-neutral-400 bg-neutral-700' },
  starter: { label: '入门版', color: 'text-blue-400 bg-blue-500/15' },
  pro: { label: '专业版', color: 'text-brand-400 bg-brand-500/15' },
  enterprise: { label: '企业版', color: 'text-purple-400 bg-purple-500/15' },
};

export default function TenantPage() {
  const [tenants, setTenants] = useState<Tenant[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [members, setMembers] = useState<Record<string, TenantMember[]>>({});
  const [usage, setUsage] = useState<Record<string, TenantUsage>>({});
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState('');
  const [newPlan, setNewPlan] = useState<Tenant['plan']>('starter');
  const [creating, setCreating] = useState(false);
  const addToast = useAppStore((s) => s.addToast);

  const fetchTenants = useCallback(async () => {
    setLoading(true);
    try {
      const res = await tenantAPI.list();
      const data = (res as { tenants?: Tenant[] })?.tenants || (Array.isArray(res) ? res : []);
      setTenants(data);
    } catch (err) {
      console.error('Fetch tenants failed:', err);
      setTenants([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchTenants();
  }, [fetchTenants]);

  // F11: 展开租户详情,加载成员和用量
  const handleExpand = async (tenantId: string) => {
    if (expandedId === tenantId) {
      setExpandedId(null);
      return;
    }
    setExpandedId(tenantId);
    if (!members[tenantId] || !usage[tenantId]) {
      try {
        const [memRes, useRes] = await Promise.all([
          tenantAPI.getMembers(tenantId).catch(() => ({ members: [] })),
          tenantAPI.getUsage(tenantId).catch(() => null),
        ]);
        const memData = (memRes as { members?: TenantMember[] })?.members || [];
        setMembers((prev) => ({ ...prev, [tenantId]: memData }));
        if (useRes) {
          const useData = (useRes as { usage?: TenantUsage })?.usage || (useRes as TenantUsage);
          setUsage((prev) => ({ ...prev, [tenantId]: useData }));
        }
      } catch (err) {
        console.error('Load detail failed:', err);
      }
    }
  };

  const handleCreate = async () => {
    if (!newName.trim()) return;
    setCreating(true);
    try {
      await tenantAPI.create({ name: newName.trim(), plan: newPlan });
      addToast({ type: 'action', title: '租户已创建', message: newName.trim() });
      setShowCreate(false);
      setNewName('');
      fetchTenants();
    } catch (err) {
      console.error('Create failed:', err);
      addToast({ type: 'alert', title: '创建失败', message: '请稍后重试' });
    } finally {
      setCreating(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-10 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
        <div className="grid grid-cols-4 gap-3">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-20 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const totalMembers = tenants.reduce((sum, t) => sum + (t.member_count || 0), 0);
  const activeCount = tenants.filter((t) => t.is_active).length;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">租户管理</h1>
          <p className="text-sm text-neutral-400 mt-1">多租户资源用量与成员管理</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowCreate(!showCreate)}
            className="flex items-center gap-1.5 px-3 py-2 bg-brand-500 text-white text-xs font-medium rounded-lg hover:bg-brand-600 transition-colors"
          >
            <Plus size={14} /> 新建租户
          </button>
          <button
            onClick={fetchTenants}
            className="p-2 bg-neutral-800 rounded-lg hover:bg-neutral-700 transition-colors"
            aria-label="刷新"
          >
            <RefreshCw size={14} className="text-neutral-400" />
          </button>
        </div>
      </div>

      {/* 统计卡片 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">租户总数</p>
            <Building2 size={14} className="text-brand-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">{tenants.length}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">总成员数</p>
            <Users size={14} className="text-info-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">{totalMembers}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">活跃租户</p>
            <Activity size={14} className="text-green-400" />
          </div>
          <p className="text-lg font-semibold text-green-400 mt-1">{activeCount}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">企业版</p>
            <Crown size={14} className="text-purple-400" />
          </div>
          <p className="text-lg font-semibold text-purple-400 mt-1">
            {tenants.filter((t) => t.plan === 'enterprise').length}
          </p>
        </div>
      </div>

      {/* 新建租户表单 */}
      {showCreate && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4"
        >
          <h3 className="text-sm font-semibold text-neutral-200 mb-3">新建租户</h3>
          <div className="flex flex-wrap gap-3 items-end">
            <div className="flex-1 min-w-[200px]">
              <label className="text-xs text-neutral-400 mb-1 block">租户名称</label>
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="例如:Acme Inc."
                className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
              />
            </div>
            <div className="flex-1 min-w-[150px]">
              <label className="text-xs text-neutral-400 mb-1 block">套餐</label>
              <select
                value={newPlan}
                onChange={(e) => setNewPlan(e.target.value as Tenant['plan'])}
                className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
              >
                <option value="free">免费版</option>
                <option value="starter">入门版</option>
                <option value="pro">专业版</option>
                <option value="enterprise">企业版</option>
              </select>
            </div>
            <button
              onClick={handleCreate}
              disabled={!newName.trim() || creating}
              className="flex items-center gap-2 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 disabled:opacity-50 transition-colors"
            >
              {creating ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
              创建
            </button>
          </div>
        </motion.div>
      )}

      {/* 租户列表 */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <h3 className="text-sm font-semibold text-neutral-200 mb-3">租户列表</h3>
        {tenants.length === 0 ? (
          <p className="text-xs text-neutral-500 text-center py-8">暂无租户</p>
        ) : (
          <div className="space-y-2">
            {tenants.map((t) => {
              const planCfg = PLAN_CONFIG[t.plan] || PLAN_CONFIG.free;
              const expanded = expandedId === t.id;
              const tenantUsage = usage[t.id];
              const tenantMembers = members[t.id] || [];
              return (
                <div key={t.id} className="bg-neutral-800/50 rounded-lg overflow-hidden">
                  <div
                    className="flex items-center gap-3 p-3 cursor-pointer hover:bg-neutral-800 transition-colors"
                    onClick={() => handleExpand(t.id)}
                  >
                    <ChevronDown size={14} className={`text-neutral-500 transition-transform ${expanded ? 'rotate-90' : ''}`} />
                    <Building2 size={14} className="text-brand-400 flex-shrink-0" />
                    <span className="text-sm font-medium text-neutral-200 flex-1">{t.name}</span>
                    <span className={`text-[10px] px-2 py-0.5 rounded font-medium ${planCfg.color}`}>{planCfg.label}</span>
                    <span className="text-xs text-neutral-500 flex items-center gap-1">
                      <Users size={11} /> {t.member_count}
                    </span>
                    <span className={`text-[10px] px-1.5 py-0.5 rounded ${t.is_active ? 'bg-green-500/15 text-green-400' : 'bg-neutral-700 text-neutral-500'}`}>
                      {t.is_active ? '活跃' : '停用'}
                    </span>
                    <span className="text-[10px] text-neutral-600 flex-shrink-0">
                      {t.created_at ? new Date(t.created_at).toLocaleDateString() : '-'}
                    </span>
                  </div>
                  {expanded && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      className="px-4 pb-3 border-t border-neutral-800"
                    >
                      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-3">
                        {/* 用量 */}
                        <div>
                          <p className="text-xs text-neutral-400 mb-2">资源用量</p>
                          {tenantUsage ? (
                            <div className="space-y-2">
                              <UsageBar label="API 调用" current={tenantUsage.api_calls_month} limit={tenantUsage.api_calls_limit} />
                              <UsageBar label="存储 (MB)" current={tenantUsage.storage_mb} limit={tenantUsage.storage_limit_mb} />
                              <UsageBar label="Agent 执行" current={tenantUsage.agent_executions_month} limit={tenantUsage.agent_executions_limit} />
                            </div>
                          ) : (
                            <p className="text-[10px] text-neutral-600">加载中...</p>
                          )}
                        </div>
                        {/* 成员 */}
                        <div>
                          <p className="text-xs text-neutral-400 mb-2">成员列表 ({tenantMembers.length})</p>
                          {tenantMembers.length > 0 ? (
                            <div className="space-y-1">
                              {tenantMembers.map((m) => (
                                <div key={m.user_id} className="flex items-center gap-2 text-xs">
                                  {m.role === 'owner' && <Crown size={11} className="text-warning-400" />}
                                  <span className="text-neutral-300">{m.user_id}</span>
                                  <span className="text-[10px] text-neutral-500 ml-auto">{m.role}</span>
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="text-[10px] text-neutral-600">加载中...</p>
                          )}
                        </div>
                      </div>
                    </motion.div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

// 用量进度条子组件
function UsageBar({ label, current, limit }: { label: string; current: number; limit: number }) {
  const pct = limit > 0 ? (current / limit) * 100 : 0;
  const color = pct > 90 ? 'bg-red-500' : pct > 70 ? 'bg-warning-500' : 'bg-green-500';
  return (
    <div>
      <div className="flex justify-between text-[10px] text-neutral-500 mb-0.5">
        <span>{label}</span>
        <span>{current.toLocaleString()} / {limit.toLocaleString()}</span>
      </div>
      <div className="h-1.5 bg-neutral-800 rounded-full overflow-hidden">
        <div className={`h-full ${color} transition-all`} style={{ width: `${Math.min(pct, 100)}%` }} />
      </div>
    </div>
  );
}