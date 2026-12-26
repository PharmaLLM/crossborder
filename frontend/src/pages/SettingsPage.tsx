import { useState, useEffect, useCallback } from 'react';
import { Shield, Key, Bell, Database, Globe, Activity, RefreshCw, Loader2, Users, Building2, Link2, X, Plus, ExternalLink, CheckCircle2, XCircle, AlertCircle } from 'lucide-react';
import api, { platformAPI, tenantAPI } from '../services/api';
import { useAppStore } from '../store';

interface PlatformItem {
  id: string;
  name: string;
  status: 'connected' | 'disconnected' | 'connecting' | 'testing';
  config_fields?: string[];
}

interface TenantItem {
  id: string;
  name: string;
  plan: string;
  status: string;
  quotas: Record<string, number>;
  usage: Record<string, number>;
}

interface TenantMember {
  id: string;
  name: string;
  email: string;
  role: string;
}

interface CredentialInfo {
  platform: string;
  configured: boolean;
  access_token: string;
  refresh_token: string;
  token_expires_at: string;
  last_sync: string;
  updated_at: string;
}

const SHOPEE_FIELDS = [
  { key: 'partner_id', label: 'Partner ID', placeholder: 'Shopee Partner ID' },
  { key: 'partner_key', label: 'Partner Key', placeholder: 'Shopee Partner Key' },
  { key: 'shop_id', label: 'Shop ID', placeholder: 'Shopee Shop ID' },
];

export default function SettingsPage() {
  const { addToast } = useAppStore();
  const [health, setHealth] = useState<Record<string, unknown>>({});
  const [metrics, setMetrics] = useState<Record<string, unknown>>({});
  const [loading, setLoading] = useState(true);

  const [platforms, setPlatforms] = useState<PlatformItem[]>([]);
  const [connectingPlatform, setConnectingPlatform] = useState<string | null>(null);
  const [platformConfig, setPlatformConfig] = useState<Record<string, string>>({});
  const [platformStatuses, setPlatformStatuses] = useState<Record<string, string>>({});

  const [shopeeCreds, setShopeeCreds] = useState<Record<string, string>>({ partner_id: '', partner_key: '', shop_id: '' });
  const [shopeeTesting, setShopeeTesting] = useState(false);
  const [shopeeAuthUrl, setShopeeAuthUrl] = useState('');
  const [shopeeCredInfo, setShopeeCredInfo] = useState<CredentialInfo | null>(null);
  const [_showShopeeConfig, _setShowShopeeConfig] = useState(false);

  const [tenants, setTenants] = useState<TenantItem[]>([]);
  const [currentTenant, setCurrentTenant] = useState<TenantItem | null>(null);
  const [tenantUsage, setTenantUsage] = useState<Record<string, number>>({});
  const [tenantMembers, setTenantMembers] = useState<TenantMember[]>([]);
  const [showCreateTenant, setShowCreateTenant] = useState(false);
  const [newTenantName, setNewTenantName] = useState('');
  const [newTenantPlan, setNewTenantPlan] = useState('free');

  const fetchStatus = useCallback(async () => {
    setLoading(true);
    try {
      const [hRes, mRes] = await Promise.all([
        api.get('/health').catch(() => ({ data: {} })),
        api.get('/observability/metrics').catch(() => ({ data: { data: {} } })),
      ]);
      setHealth(hRes.data || {});
      setMetrics(mRes.data?.data || mRes.data || {});
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchPlatforms = useCallback(async () => {
    try {
      const res = await platformAPI.list();
      const list = Array.isArray(res) ? res : res.platforms || res.data || [];
      setPlatforms(list.map((p: any) => ({
        id: p.id || p.platform || p.name,
        name: p.name || p.platform || p.id,
        status: p.connected === true ? 'connected' : 'disconnected',
        config_fields: p.config_fields || ['api_key', 'api_secret'],
      })));
      // 使用 Promise.allSettled 处理每个平台的状态查询，避免单个失败影响整体
      await Promise.allSettled(list.map(async (p: any) => {
        const pName = p.id || p.platform || p.name;
        try {
          const status = await platformAPI.getStatus(pName);
          setPlatformStatuses(prev => ({ ...prev, [pName]: status.data?.connected === true ? 'connected' : 'disconnected' }));
        } catch {
          // silent
        }
      }));
    } catch {
      setPlatforms([
        { id: 'amazon', name: 'Amazon SP-API', status: 'disconnected', config_fields: ['api_key', 'api_secret', 'seller_id'] },
        { id: 'shopee', name: 'Shopee API', status: 'disconnected', config_fields: ['partner_id', 'partner_key', 'shop_id'] },
        { id: 'tiktok', name: 'TikTok Shop API', status: 'disconnected', config_fields: ['api_key', 'api_secret', 'shop_id'] },
        { id: 'lazada', name: 'Lazada API', status: 'disconnected', config_fields: ['api_key', 'api_secret'] },
      ]);
    }
  }, []);

  const fetchShopeeCredentials = useCallback(async () => {
    try {
      const res = await platformAPI.getCredentials('shopee');
      const data = res?.data || res;
      setShopeeCredInfo(data);
      if (data?.configured) {
        setPlatformStatuses(prev => ({ ...prev, shopee: 'connected' }));
      }
    } catch {
      // silent
    }
  }, []);

  const fetchTenantDetails = useCallback(async (tenantId: string) => {
    try {
      const usage = await tenantAPI.getUsage(tenantId);
      setTenantUsage(usage.usage || usage);
    } catch { /* silent */ }
    try {
      const members = await tenantAPI.getMembers(tenantId);
      setTenantMembers(Array.isArray(members) ? members : members.members || []);
    } catch { /* silent */ }
  }, []);

  const fetchTenants = useCallback(async () => {
    try {
      const res = await tenantAPI.list();
      const list = Array.isArray(res) ? res : res.tenants || res.data || [];
      setTenants(list);
      if (list.length > 0) {
        const t = list[0];
        setCurrentTenant(t);
        await fetchTenantDetails(t.id);
      }
    } catch {
      // silent
    }
  }, [fetchTenantDetails]);

  useEffect(() => { fetchStatus(); fetchPlatforms(); fetchShopeeCredentials(); fetchTenants(); }, [fetchStatus, fetchPlatforms, fetchShopeeCredentials, fetchTenants]);

  const handleConnectPlatform = async (platformId: string) => {
    setConnectingPlatform(platformId);
    try {
      await platformAPI.connect(platformId, platformConfig);
      setPlatforms(prev => prev.map(p => p.id === platformId ? { ...p, status: 'connected' as const } : p));
      setPlatformStatuses(prev => ({ ...prev, [platformId]: 'connected' }));
      setConnectingPlatform(null);
      setPlatformConfig({});
      addToast({ type: 'action', title: '连接成功', message: `${platformId} 已成功连接` });
    } catch {
      addToast({ type: 'alert', title: '连接失败', message: '请检查配置信息' });
      setConnectingPlatform(null);
    }
  };

  const handleShopeeSaveCredentials = async () => {
    try {
      await platformAPI.saveCredentials('shopee', shopeeCreds);
      addToast({ type: 'action', title: '凭证已保存', message: 'Shopee 凭证已保存' });
      fetchShopeeCredentials();
    } catch {
      addToast({ type: 'alert', title: '保存失败', message: '请检查凭证信息' });
    }
  };

  const handleShopeeTestConnection = async () => {
    setShopeeTesting(true);
    setPlatformStatuses(prev => ({ ...prev, shopee: 'testing' }));
    try {
      await platformAPI.saveCredentials('shopee', shopeeCreds);
      const res = await platformAPI.testConnection('shopee');
      const data = res?.data || res;
      if (data?.connected) {
        setPlatformStatuses(prev => ({ ...prev, shopee: 'connected' }));
        addToast({ type: 'action', title: '连接成功', message: `Shopee 已连接${data.shop_name ? ` - ${data.shop_name}` : ''}` });
      } else {
        setPlatformStatuses(prev => ({ ...prev, shopee: 'disconnected' }));
        addToast({ type: 'alert', title: '连接失败', message: data?.message || '请检查凭证是否正确' });
      }
    } catch {
      setPlatformStatuses(prev => ({ ...prev, shopee: 'disconnected' }));
      addToast({ type: 'alert', title: '测试失败', message: '无法连接到 Shopee API' });
    } finally {
      setShopeeTesting(false);
    }
  };

  const handleShopeeConnect = async () => {
    try {
      const res = await platformAPI.connect('shopee', { redirect_uri: window.location.origin + '/settings' });
      const data = res?.data || res;
      if (data?.auth_url) {
        setShopeeAuthUrl(data.auth_url);
      }
    } catch {
      addToast({ type: 'alert', title: '获取授权链接失败', message: '请先配置 Partner ID 和 Partner Key' });
    }
  };

  const handleCreateTenant = async () => {
    if (!newTenantName.trim()) return;
    try {
      await tenantAPI.create({ name: newTenantName, plan: newTenantPlan });
      setShowCreateTenant(false);
      setNewTenantName('');
      setNewTenantPlan('free');
      addToast({ type: 'action', title: '租户创建成功', message: `${newTenantName} 已创建` });
      fetchTenants();
    } catch {
      addToast({ type: 'alert', title: '创建失败', message: '请稍后重试' });
    }
  };

  const guardrailStats = useGuardrailStats();

  const llmStatus: 'active' | 'inactive' = health.llm_configured ? 'active' : 'inactive';

  const shopeeStatus = platformStatuses['shopee'] || 'disconnected';

  const sections = [
    {
      id: 'ai',
      title: 'AI 模型配置',
      icon: Activity,
      items: [
        { label: 'LLM 状态', status: llmStatus, desc: `主模型 ${health.llm_configured ? '已配置' : 'API Key 未设置'}` },
        { label: '向量模型', status: 'active' as const, desc: 'text2vec-base-chinese (768维)' },
      ],
    },
    {
      id: 'observability',
      title: '运行状态',
      icon: Activity,
      items: [
        { label: '服务运行时间', status: 'active' as const, desc: `${Math.floor(Number(metrics.uptime_seconds || 0) / 3600)}h ${Math.floor((Number(metrics.uptime_seconds || 0) % 3600) / 60)}m` },
        { label: '总请求数', status: 'active' as const, desc: `${metrics.total_requests || 0} 次请求` },
        { label: 'P95 延迟', status: Number(metrics.p95_latency_ms || 0) < 500 ? 'active' as const : 'inactive' as const, desc: `${Number(metrics.p95_latency_ms || 0).toFixed(0)}ms` },
      ],
    },
    {
      id: 'security',
      title: '安全与护栏',
      icon: Shield,
      items: [
        { label: '内容安全检测', status: 'active' as const, desc: `已检测 ${guardrailStats.total_checks || 0} 次 · 拦截率 ${((guardrailStats.pass_rate || 1) * 100).toFixed(0)}%` },
        { label: '高风险操作审批', status: 'active' as const, desc: '暂停广告/退款等操作需人工确认' },
        { label: '操作审计日志', status: 'active' as const, desc: '所有 AI 操作已记录' },
      ],
    },
    {
      id: 'notification',
      title: '通知偏好',
      icon: Bell,
      items: [
        { label: '库存预警通知', status: 'active' as const, desc: '站内信/WS 实时推送' },
        { label: '负面评论告警', status: 'active' as const, desc: 'WebSocket 实时推送' },
        { label: '日报推送', status: 'active' as const, desc: 'Degraded · 尚未配置 SMTP' },
      ],
    },
    {
      id: 'data',
      title: '数据与隐私',
      icon: Database,
      items: [
        { label: '数据存储', status: 'active' as const, desc: 'SQLite WAL · 本地文件' },
        { label: '向量数据库', status: 'active' as const, desc: 'sqlite-vec · 本地运行' },
      ],
    },
  ];

  const statusIcon = (status: string) => {
    if (status === 'connected') return <CheckCircle2 size={14} className="text-success-500" />;
    if (status === 'testing') return <Loader2 size={14} className="text-warning-500 animate-spin" />;
    return <XCircle size={14} className="text-neutral-500" />;
  };

  const statusBadge = (status: string) => {
    const labels: Record<string, string> = { connected: '已连接', disconnected: '未连接', testing: '测试中' };
    const colors: Record<string, string> = {
      connected: 'bg-success-500/15 text-success-400',
      disconnected: 'bg-neutral-800 text-neutral-500',
      testing: 'bg-warning-500/15 text-warning-400',
    };
    return (
      <span className={`text-xs px-2.5 py-1 rounded-full flex items-center gap-1.5 ${colors[status] || colors.disconnected}`}>
        {statusIcon(status)}
        {labels[status] || '未知'}
      </span>
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">设置</h1>
          <p className="text-sm text-neutral-400 mt-1">管理平台集成、AI 模型、安全护栏与通知偏好</p>
        </div>
        <button onClick={fetchStatus} className="flex items-center gap-1.5 text-xs text-neutral-500 hover:text-neutral-300 transition-colors">
          <RefreshCw size={12} className={loading ? 'animate-spin' : ''} /> 刷新
        </button>
      </div>

      {/* Shopee Connection Section - Enhanced */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
        <div className="p-5 border-b border-neutral-800 bg-gradient-to-r from-orange-500/5 to-transparent">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-orange-500/15"><Link2 size={18} className="text-orange-400" /></div>
              <div>
                <h3 className="text-sm font-semibold text-neutral-100">Shopee Open API 连接</h3>
                <p className="text-xs text-neutral-500 mt-0.5">配置 Shopee API 凭证以启用实时数据同步</p>
              </div>
            </div>
            {statusBadge(shopeeStatus)}
          </div>
        </div>

        <div className="p-5 space-y-4">
          {/* Credential Fields */}
          <div className="space-y-3">
            <p className="text-xs font-medium text-neutral-400">API 凭证配置</p>
            {SHOPEE_FIELDS.map((field) => (
              <div key={field.key}>
                <label className="text-xs text-neutral-500 mb-1 block">{field.label}</label>
                <input
                  type={field.key === 'partner_key' ? 'password' : 'text'}
                  value={shopeeCreds[field.key] || ''}
                  onChange={(e) => setShopeeCreds(prev => ({ ...prev, [field.key]: e.target.value }))}
                  placeholder={field.placeholder}
                  className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-orange-500/30 text-neutral-200"
                />
              </div>
            ))}
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap gap-2">
            <button
              onClick={handleShopeeSaveCredentials}
              disabled={!shopeeCreds.partner_id || !shopeeCreds.partner_key}
              className="px-3 py-1.5 text-xs font-medium rounded-lg bg-orange-500/15 text-orange-400 hover:bg-orange-500/25 transition-colors disabled:opacity-50"
            >
              保存凭证
            </button>
            <button
              onClick={handleShopeeTestConnection}
              disabled={shopeeTesting || !shopeeCreds.partner_id || !shopeeCreds.partner_key}
              className="px-3 py-1.5 text-xs font-medium rounded-lg bg-brand-500/15 text-brand-400 hover:bg-brand-500/25 transition-colors disabled:opacity-50 flex items-center gap-1"
            >
              {shopeeTesting ? <Loader2 size={12} className="animate-spin" /> : <Activity size={12} />}
              测试连接
            </button>
            <button
              onClick={handleShopeeConnect}
              disabled={!shopeeCreds.partner_id || !shopeeCreds.partner_key}
              className="px-3 py-1.5 text-xs font-medium rounded-lg bg-purple-500/15 text-purple-400 hover:bg-purple-500/25 transition-colors disabled:opacity-50 flex items-center gap-1"
            >
              <ExternalLink size={12} />
              获取授权
            </button>
          </div>

          {/* OAuth URL Display */}
          {shopeeAuthUrl && (
            <div className="p-3 bg-neutral-800/50 rounded-lg">
              <p className="text-xs text-neutral-400 mb-1">OAuth 授权链接（点击下方链接完成授权）：</p>
              <a
                href={shopeeAuthUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs text-orange-400 hover:text-orange-300 break-all underline"
              >
                {shopeeAuthUrl}
              </a>
            </div>
          )}

          {/* Connection Info */}
          {shopeeCredInfo && (
            <div className="grid grid-cols-2 gap-3">
              {shopeeCredInfo.token_expires_at && (
                <div className="p-2.5 bg-neutral-800/50 rounded-lg">
                  <p className="text-[10px] text-neutral-500">Token 过期时间</p>
                  <p className="text-xs text-neutral-300 mt-0.5">{shopeeCredInfo.token_expires_at}</p>
                </div>
              )}
              {shopeeCredInfo.last_sync && (
                <div className="p-2.5 bg-neutral-800/50 rounded-lg">
                  <p className="text-[10px] text-neutral-500">最后同步</p>
                  <p className="text-xs text-neutral-300 mt-0.5">{shopeeCredInfo.last_sync}</p>
                </div>
              )}
              {shopeeCredInfo.updated_at && (
                <div className="p-2.5 bg-neutral-800/50 rounded-lg">
                  <p className="text-[10px] text-neutral-500">凭证更新时间</p>
                  <p className="text-xs text-neutral-300 mt-0.5">{shopeeCredInfo.updated_at}</p>
                </div>
              )}
              <div className="p-2.5 bg-neutral-800/50 rounded-lg">
                <p className="text-[10px] text-neutral-500">Access Token</p>
                <p className="text-xs text-neutral-300 mt-0.5">{shopeeCredInfo.access_token || '未配置'}</p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Other Platforms */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
        <div className="p-5 border-b border-neutral-800 bg-gradient-to-r from-brand-500/5 to-transparent">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-brand-500/15"><Globe size={18} className="text-brand-400" /></div>
            <h3 className="text-sm font-semibold text-neutral-100">其他平台适配器</h3>
          </div>
        </div>
        <div className="divide-y divide-neutral-800">
          {platforms.filter(p => p.id !== 'shopee').map((platform) => {
            const effectiveStatus = platformStatuses[platform.id] || platform.status;
            return (
              <div key={platform.id} className="px-5 py-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <span className={`w-2 h-2 rounded-full ${effectiveStatus === 'connected' ? 'bg-success-500' : 'bg-neutral-600'}`} />
                    <div>
                      <p className="text-sm text-neutral-200">{platform.name}</p>
                      <p className="text-xs text-neutral-500 mt-0.5">
                        {effectiveStatus === 'connected' ? '已连接' : '未连接'}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs px-2 py-0.5 rounded bg-neutral-800 text-neutral-500 flex items-center gap-1">
                      <AlertCircle size={10} />
                      API 对接开发中
                    </span>
                    {effectiveStatus !== 'connected' && (
                      <button
                        onClick={() => setConnectingPlatform(connectingPlatform === platform.id ? null : platform.id)}
                        className="px-3 py-1 text-xs font-medium rounded-lg bg-brand-500/15 text-brand-400 hover:bg-brand-500/25 transition-colors"
                      >
                        连接
                      </button>
                    )}
                  </div>
                </div>
                {connectingPlatform === platform.id && (
                  <div className="mt-3 p-3 bg-neutral-800/50 rounded-lg space-y-2">
                    {(platform.config_fields || ['api_key', 'api_secret']).map((field) => (
                      <input
                        key={field}
                        type="text"
                        value={platformConfig[field] || ''}
                        onChange={(e) => setPlatformConfig(prev => ({ ...prev, [field]: e.target.value }))}
                        placeholder={field.replace(/_/g, ' ').toUpperCase()}
                        className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30"
                      />
                    ))}
                    <div className="flex justify-end gap-2">
                      <button onClick={() => { setConnectingPlatform(null); setPlatformConfig({}); }} className="px-3 py-1.5 text-xs text-neutral-400 hover:text-neutral-300 transition-colors">取消</button>
                      <button
                        onClick={() => handleConnectPlatform(platform.id)}
                        disabled={connectingPlatform === platform.id && Object.values(platformConfig).every(v => !v)}
                        className="px-3 py-1.5 text-xs font-medium rounded-lg bg-brand-500 text-white hover:bg-brand-600 transition-colors disabled:opacity-50 flex items-center gap-1"
                      >
                        {connectingPlatform === platform.id ? <Loader2 size={12} className="animate-spin" /> : null}
                        确认连接
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
          {platforms.filter(p => p.id !== 'shopee').length === 0 && (
            <div className="px-5 py-6 text-center">
              <Globe size={24} className="text-neutral-500 mx-auto mb-2" />
              <p className="text-xs text-neutral-500">暂无其他平台适配器</p>
            </div>
          )}
        </div>
      </div>

      {/* Tenant Management */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
        <div className="p-5 border-b border-neutral-800 bg-gradient-to-r from-purple-500/5 to-transparent">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-purple-500/15"><Building2 size={18} className="text-purple-400" /></div>
              <h3 className="text-sm font-semibold text-neutral-100">租户管理</h3>
              {tenants.length > 1 && (
                <select
                  value={currentTenant?.id || ''}
                  onChange={(e) => {
                    const t = tenants.find(t => t.id === e.target.value);
                    if (t) {
                      setCurrentTenant(t);
                      // 切换租户后重新拉取该租户的用量与成员数据
                      fetchTenantDetails(t.id);
                    }
                  }}
                  className="px-2 py-1 text-xs bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30 text-neutral-300"
                >
                  {tenants.map(t => (
                    <option key={t.id} value={t.id}>{t.name}</option>
                  ))}
                </select>
              )}
            </div>
            <button
              onClick={() => setShowCreateTenant(!showCreateTenant)}
              className="flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-purple-500/15 text-purple-400 hover:bg-purple-500/25 transition-colors"
            >
              {showCreateTenant ? <X size={12} /> : <Plus size={12} />}
              {showCreateTenant ? '取消' : '创建租户'}
            </button>
          </div>
        </div>

        {showCreateTenant && (
          <div className="p-4 border-b border-neutral-800 bg-neutral-800/50">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <input
                type="text"
                value={newTenantName}
                onChange={(e) => setNewTenantName(e.target.value)}
                placeholder="租户名称..."
                className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
              />
              <select
                value={newTenantPlan}
                onChange={(e) => setNewTenantPlan(e.target.value)}
                className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
              >
                <option value="free">免费版</option>
                <option value="pro">专业版</option>
                <option value="enterprise">企业版</option>
              </select>
              <button
                onClick={handleCreateTenant}
                className="px-4 py-2 bg-purple-500 text-white text-sm font-medium rounded-lg hover:bg-purple-600 transition-colors"
              >
                创建
              </button>
            </div>
          </div>
        )}

        {currentTenant ? (
          <div className="divide-y divide-neutral-800">
            <div className="px-5 py-4">
              <div className="flex items-center gap-3 mb-3">
                <div className="p-2 rounded-lg bg-purple-500/10">
                  <Building2 size={16} className="text-purple-400" />
                </div>
                <div>
                  <p className="text-sm font-medium text-neutral-200">{currentTenant.name}</p>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span className="text-xs text-neutral-500">{currentTenant.plan || 'free'}</span>
                    <span className="text-xs text-neutral-600">·</span>
                    <span className={`text-xs px-1.5 py-0.5 rounded ${currentTenant.status === 'active' ? 'bg-success-500/15 text-success-400' : 'bg-neutral-800 text-neutral-500'}`}>
                      {currentTenant.status === 'active' ? '活跃' : currentTenant.status}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            <div className="px-5 py-4">
              <p className="text-xs font-medium text-neutral-400 mb-3">用量与配额</p>
              <div className="space-y-2">
                {Object.entries(currentTenant.quotas || {}).map(([key, quota]) => {
                  const used = tenantUsage[key] || currentTenant.usage?.[key] || 0;
                  const pct = quota > 0 ? Math.min((used / quota) * 100, 100) : 0;
                  return (
                    <div key={key}>
                      <div className="flex justify-between text-xs mb-1">
                        <span className="text-neutral-400">{key}</span>
                        <span className="text-neutral-500">{used} / {quota}</span>
                      </div>
                      <div className="w-full h-1.5 bg-neutral-800 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${pct > 90 ? 'bg-red-500' : pct > 70 ? 'bg-warning-500' : 'bg-brand-500'}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
                {Object.keys(currentTenant.quotas || {}).length === 0 && (
                  <p className="text-xs text-neutral-500">暂无配额信息</p>
                )}
              </div>
            </div>

            <div className="px-5 py-4">
              <p className="text-xs font-medium text-neutral-400 mb-3">成员列表</p>
              {tenantMembers.length === 0 ? (
                <p className="text-xs text-neutral-500">暂无成员</p>
              ) : (
                <div className="space-y-2">
                  {tenantMembers.map((member) => (
                    <div key={member.id} className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className="w-6 h-6 rounded-full bg-brand-500/15 flex items-center justify-center">
                          <Users size={10} className="text-brand-400" />
                        </div>
                        <div>
                          <p className="text-xs text-neutral-200">{member.name}</p>
                          <p className="text-[10px] text-neutral-500">{member.email}</p>
                        </div>
                      </div>
                      <span className="text-[10px] px-1.5 py-0.5 bg-neutral-800 text-neutral-400 rounded">{member.role}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="px-5 py-8 text-center">
            <Building2 size={32} className="text-neutral-500 mx-auto mb-2" />
            <p className="text-xs text-neutral-500">暂无租户信息</p>
          </div>
        )}
      </div>

      {/* Other Settings Sections */}
      <div className="space-y-4">
        {sections.map((section) => {
          const Icon = section.icon;
          return (
            <div key={section.id} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
              <div className="p-5 border-b border-neutral-800 bg-gradient-to-r from-brand-500/5 to-transparent">
                <div className="flex items-center gap-3">
                  <div className="p-2 rounded-lg bg-brand-500/15"><Icon size={18} className="text-brand-400" /></div>
                  <h3 className="text-sm font-semibold text-neutral-100">{section.title}</h3>
                </div>
              </div>
              <div className="divide-y divide-neutral-800">
                {section.items.map((item) => (
                  <div key={item.label} className="px-5 py-3 flex items-center justify-between">
                    <div>
                      <p className="text-sm text-neutral-200">{item.label}</p>
                      <p className="text-xs text-neutral-500 mt-0.5">{item.desc}</p>
                    </div>
                    <span className={`text-xs px-2.5 py-1 rounded-full flex items-center gap-1.5 ${
                      item.status === 'active' ? 'bg-success-500/15 text-success-400' : 'bg-neutral-800 text-neutral-500'
                    }`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${item.status === 'active' ? 'bg-success-500' : 'bg-neutral-600'}`} />
                      {item.status === 'active' && '运行中'}
                      {item.status === 'inactive' && '未配置'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-5 bg-gradient-to-r from-warning-500/5 to-transparent">
        <div className="flex items-start gap-3">
          <div className="p-2 rounded-lg bg-warning-500/15"><Key size={18} className="text-warning-400" /></div>
          <div>
            <h3 className="text-sm font-semibold text-neutral-100">API 密钥管理</h3>
            <p className="text-xs text-neutral-400 mt-1">LLM API Key 配置在 .env 文件中。如需更换密钥，请修改 API_KEY 环境变量。</p>
          </div>
        </div>
      </div>
    </div>
  );
}

function useGuardrailStats(): { total_checks: number; pass_rate: number } {
  const [stats, setStats] = useState({ total_checks: 0, pass_rate: 1 });
  useEffect(() => {
    api.get('/guardrails/stats').then((r) => {
      const d = r.data?.data || r.data || {};
      setStats({ total_checks: d.total_checks || 0, pass_rate: d.pass_rate ?? 1 });
    }).catch(() => {});
  }, []);
  return stats;
}
