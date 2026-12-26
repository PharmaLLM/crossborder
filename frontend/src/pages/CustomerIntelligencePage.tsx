import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { UserCheck, Users, AlertTriangle, Heart, Loader2 } from 'lucide-react';
import { useAppStore } from '../store';
import { customerIntelligenceAPI, ordersAPI } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import type {
  CustomerSegment, ChurnData, ChurnRiskItem, CLVData, CLVSegment,
  SegmentData, RetentionData, RetentionStrategy,
} from '../types';

type ParseableData = SegmentData | RetentionData | ChurnData | CLVData | Array<CustomerSegment | RetentionStrategy | ChurnRiskItem | CLVSegment> | null | undefined;

function parseItems(data: ParseableData): Array<CustomerSegment | RetentionStrategy | ChurnRiskItem | CLVSegment> {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  const d = data as SegmentData & RetentionData;
  if (d.segments) return d.segments;
  if (d.customers) return d.customers;
  if (d.items) return d.items;
  if (d.strategies) return d.strategies;
  return [];
}

export default function CustomerIntelligencePage() {
  const { addToast } = useAppStore();
  const [loading, setLoading] = useState(true);
  const [platform, setPlatform] = useState('');
  const [activeTab, setActiveTab] = useState<'segment' | 'churn' | 'clv' | 'retention'>('segment');
  const [toolLoading, setToolLoading] = useState(false);
  const [segmentData, setSegmentData] = useState<SegmentData | CustomerSegment[] | null>(null);
  const [churnData, setChurnData] = useState<ChurnData | ChurnRiskItem[] | null>(null);
  const [clvData, setClvData] = useState<CLVData | CLVSegment[] | null>(null);
  const [retentionData, setRetentionData] = useState<RetentionData | RetentionStrategy[] | null>(null);
  const [_orders, setOrders] = useState<Array<Record<string, unknown>>>([]);

  useEffect(() => {
    const loadDashboard = async () => {
      try {
        const [seg, churn, clv, ord] = await Promise.all([
          customerIntelligenceAPI.segment(platform).catch(() => null),
          customerIntelligenceAPI.predictChurn(platform).catch(() => null),
          customerIntelligenceAPI.calculateCLV(platform).catch(() => null),
          ordersAPI.list('all', 100).catch(() => []),
        ]);

        if (seg) {
          let parsed: unknown = seg;
          try { if (typeof seg === 'string') parsed = JSON.parse(seg); } catch {}
          setSegmentData(parsed as SegmentData);
        }
        if (churn) {
          let parsed: unknown = churn;
          try { if (typeof churn === 'string') parsed = JSON.parse(churn); } catch {}
          setChurnData(parsed as ChurnData);
        }
        if (clv) {
          let parsed: unknown = clv;
          try { if (typeof clv === 'string') parsed = JSON.parse(clv); } catch {}
          setClvData(parsed as CLVData);
        }
        const orderList: Array<Record<string, unknown>> = Array.isArray(ord)
          ? (ord as Array<Record<string, unknown>>)
          : (ord as { orders?: Array<Record<string, unknown>>; data?: Array<Record<string, unknown>> })?.orders
            || (ord as { data?: Array<Record<string, unknown>> })?.data
            || [];
        setOrders(orderList);
      } catch {}
      setLoading(false);
    };
    loadDashboard();
  }, []);

  const segments = parseItems(segmentData as ParseableData) as CustomerSegment[];
  const segmentCounts: Record<string, number> = {};
  segments.forEach((item) => {
    const name = String(item.segment || item.name || item.group || 'unknown');
    const key = name.toLowerCase().replace(/\s+/g, '_');
    segmentCounts[key] = (segmentCounts[key] || 0) + Number(item.count || item.size || 0);
  });

  const defaultSegments = {
    high_value: segmentCounts.high_value || segmentCounts['高价值'] || 0,
    potential: segmentCounts.potential || segmentCounts['潜力客户'] || 0,
    at_risk: segmentCounts.at_risk || segmentCounts['流失风险'] || 0,
    dormant: segmentCounts.dormant || segmentCounts['沉睡客户'] || 0,
  };

  const maxSegmentCount = Math.max(...Object.values(defaultSegments), 1);

  const churnDataObj = (churnData && !Array.isArray(churnData)) ? churnData as ChurnData : null;
  const churnItems = churnDataObj?.high_risk || [];
  const topChurnRisk: ChurnRiskItem[] = (Array.isArray(churnItems)
    ? churnItems as ChurnRiskItem[]
    : (parseItems(churnData as ParseableData) as ChurnRiskItem[]))
    .sort((a, b) => (b.churn_probability || b.churn_risk || 0) - (a.churn_probability || a.churn_risk || 0))
    .slice(0, 5);

  const clvDataObj = (clvData && !Array.isArray(clvData)) ? clvData as CLVData : null;
  const avgClv = clvDataObj?.avg_clv || clvDataObj?.average_clv || 0;
  const clvSegments = clvDataObj?.segments || [];
  const topClvCustomers: CLVSegment[] = (Array.isArray(clvSegments)
    ? clvSegments
    : (parseItems(clvData as ParseableData) as CLVSegment[]))
    .sort((a, b) => (b.clv || b.value || 0) - (a.clv || a.value || 0))
    .slice(0, 5);

  const handleAnalyze = () => {
    setToolLoading(true);
    const apiCall = activeTab === 'segment'
      ? customerIntelligenceAPI.segment(platform)
      : activeTab === 'churn'
      ? customerIntelligenceAPI.predictChurn(platform)
      : activeTab === 'clv'
      ? customerIntelligenceAPI.calculateCLV(platform)
      : customerIntelligenceAPI.getRetentionStrategy('high_value', platform || 'all');

    apiCall.then((data) => {
      let parsed: unknown = data;
      try { if (typeof data === 'string') parsed = JSON.parse(data); } catch {}
      if (activeTab === 'segment') setSegmentData(parsed as SegmentData);
      else if (activeTab === 'churn') setChurnData(parsed as ChurnData);
      else if (activeTab === 'clv') setClvData(parsed as CLVData);
      else setRetentionData(parsed as RetentionData);
      setToolLoading(false);
      addToast({ type: 'action', title: '分析完成', message: `客户${activeTab === 'segment' ? '分群' : activeTab === 'churn' ? '流失预测' : activeTab === 'clv' ? 'CLV' : '留存策略'}已更新` });
    }).catch(() => { setToolLoading(false); });
  };

  const tabs = [
    { key: 'segment' as const, label: '客户分群', icon: Users },
    { key: 'churn' as const, label: '流失预测', icon: AlertTriangle },
    { key: 'clv' as const, label: 'CLV计算', icon: UserCheck },
    { key: 'retention' as const, label: '留存策略', icon: Heart },
  ];

  const renderDeepContent = () => {
    if (activeTab === 'segment' && segmentData) {
      return (
        <div className="divide-y divide-neutral-800">
          {(parseItems(segmentData as ParseableData) as CustomerSegment[]).slice(0, 8).map((item, i) => (
            <div key={i} className="p-3 flex items-center justify-between hover:bg-neutral-800 transition-colors">
              <div>
                <p className="text-sm font-medium text-neutral-100">{String(item.segment || item.name || item.group || `群体 ${i + 1}`)}</p>
                <p className="text-xs text-neutral-400">{String(item.description || item.characteristic || '')}</p>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs text-neutral-400">{String(item.count || item.size || 0)} 人</span>
                <StatusBadge status={String(item.value_level || item.status || 'normal')} />
              </div>
            </div>
          ))}
        </div>
      );
    }

    if (activeTab === 'churn' && churnData) {
      const cd = churnDataObj;
      return (
        <div className="p-4 space-y-3">
          <div className="flex justify-between text-sm"><span className="text-neutral-400">高风险客户</span><span className="text-danger-400 font-semibold">{cd?.high_risk && typeof cd.high_risk === 'number' ? cd.high_risk : cd?.high_risk_count || 0}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">中风险客户</span><span className="text-warning-400 font-semibold">{cd?.medium_risk || cd?.medium_risk_count || 0}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">低风险客户</span><span className="text-success-500 font-semibold">{cd?.low_risk || cd?.low_risk_count || 0}</span></div>
          {cd?.avg_churn_probability && (
            <div className="flex justify-between text-sm mt-3 pt-3 border-t border-neutral-800">
              <span className="text-neutral-400">平均流失概率</span><span className="text-brand-400 font-semibold">{cd.avg_churn_probability}%</span>
            </div>
          )}
        </div>
      );
    }

    if (activeTab === 'clv' && clvData) {
      const cd = clvDataObj;
      return (
        <div className="p-4 space-y-3">
          <div className="flex justify-between text-sm"><span className="text-neutral-400">平均CLV</span><span className="text-brand-400 font-semibold">${cd?.avg_clv || cd?.average_clv || '-'}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">最高CLV</span><span className="text-success-500 font-semibold">${cd?.max_clv || cd?.highest_clv || '-'}</span></div>
          <div className="flex justify-between text-sm"><span className="text-neutral-400">最低CLV</span><span className="text-danger-400 font-semibold">${cd?.min_clv || cd?.lowest_clv || '-'}</span></div>
          {cd?.segments && Array.isArray(cd.segments) && (
            <div className="mt-3 pt-3 border-t border-neutral-800 space-y-2">
              <p className="text-xs font-medium text-neutral-400">CLV分群</p>
              {cd.segments.slice(0, 5).map((seg, i) => (
                <div key={i} className="flex justify-between text-xs"><span className="text-neutral-300">{seg.name || seg.segment}</span><span className="text-neutral-200">${seg.clv || seg.value}</span></div>
              ))}
            </div>
          )}
        </div>
      );
    }

    if (activeTab === 'retention' && retentionData) {
      return (
        <div className="divide-y divide-neutral-800">
          {(parseItems(retentionData as ParseableData) as RetentionStrategy[]).slice(0, 8).map((item, i) => (
            <div key={i} className="p-3">
              <p className="text-sm font-medium text-neutral-100">{item.strategy || item.name || item.action || `策略 ${i + 1}`}</p>
              {item.description && <p className="text-xs text-neutral-400 mt-1">{item.description}</p>}
              {item.target_segment && <span className="inline-block mt-1 text-xs text-brand-400">{item.target_segment}</span>}
            </div>
          ))}
        </div>
      );
    }

    return <EmptyState title="暂无数据" description="选择平台后开始分析" />;
  };

  const segmentBarColors: Record<string, string> = {
    high_value: 'bg-success-500',
    potential: 'bg-info-400',
    at_risk: 'bg-warning-400',
    dormant: 'bg-neutral-500',
  };

  const segmentLabels: Record<string, string> = {
    high_value: '高价值',
    potential: '潜力客户',
    at_risk: '流失风险',
    dormant: '沉睡客户',
  };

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
        <div className="flex items-center justify-center py-20">
          <Loader2 className="animate-spin text-brand-400" size={32} />
        </div>
      </div>
    );
  }

  return (
    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-neutral-200">客户智能</h2>
          <p className="text-xs text-neutral-500 mt-0.5">客户分群、流失预测与CLV分析</p>
        </div>
        <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="px-3 py-1.5 text-xs border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
          <option value="">全部平台</option>
          <option value="amazon">Amazon</option>
          <option value="shopee">Shopee</option>
          <option value="tiktok">TikTok</option>
        </select>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="客户分群" value={segments.length} icon={Users} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="流失风险" value={churnDataObj?.high_risk && typeof churnDataObj.high_risk === 'number' ? churnDataObj.high_risk : churnDataObj?.high_risk_count || topChurnRisk.length} icon={AlertTriangle} color="text-warning-400" bgColor="bg-warning-500/15" />
        <StatCard title="平均CLV" value={avgClv ? `$${avgClv}` : '-'} icon={UserCheck} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="留存策略" value={retentionData ? parseItems(retentionData as ParseableData).length : 0} icon={Heart} color="text-success-500" bgColor="bg-success-500/15" />
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800">
          <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
            <Users size={16} className="text-info-400" />
            客户分群分布
          </h3>
        </div>
        <div className="p-4 space-y-3">
          {Object.entries(defaultSegments).map(([key, count]) => (
            <div key={key}>
              <div className="flex justify-between text-sm mb-1">
                <span className="text-neutral-400">{segmentLabels[key] || key}</span>
                <span className="text-neutral-200 font-semibold">{count}</span>
              </div>
              <div className="w-full bg-neutral-800 rounded-full h-3">
                <div className={`h-3 rounded-full ${segmentBarColors[key] || 'bg-brand-500'} transition-all`} style={{ width: `${maxSegmentCount > 0 ? (count / maxSegmentCount) * 100 : 0}%` }} />
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
          <div className="p-4 border-b border-neutral-800">
            <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
              <AlertTriangle size={16} className="text-warning-400" />
              流失风险 Top 5
            </h3>
          </div>
          {topChurnRisk.length === 0 ? (
            <EmptyState title="暂无流失风险数据" description="加载数据后自动分析" />
          ) : (
            <div className="divide-y divide-neutral-800">
              {topChurnRisk.map((item, i) => {
                const prob = item.churn_probability || item.churn_risk || 0;
                return (
                  <div key={i} className="p-3 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                    <div>
                      <p className="text-sm font-medium text-neutral-100">{item.customer_id || item.name || item.customer_name || `客户 ${i + 1}`}</p>
                      {item.last_order_days && <p className="text-xs text-neutral-400">上次下单: {item.last_order_days}天前</p>}
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-16 bg-neutral-800 rounded-full h-2">
                        <div className={`h-2 rounded-full ${prob > 70 ? 'bg-danger-400' : prob > 40 ? 'bg-warning-400' : 'bg-success-500'}`} style={{ width: `${prob}%` }} />
                      </div>
                      <span className={`text-xs font-semibold ${prob > 70 ? 'text-danger-400' : prob > 40 ? 'text-warning-400' : 'text-success-500'}`}>
                        {prob.toFixed ? prob.toFixed(0) : prob}%
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
          <div className="p-4 border-b border-neutral-800">
            <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
              <UserCheck size={16} className="text-brand-400" />
              CLV 概览
            </h3>
          </div>
          <div className="p-4 space-y-3">
            <div className="flex justify-between text-sm">
              <span className="text-neutral-400">平均 CLV</span>
              <span className="text-brand-400 font-semibold">${avgClv || '-'}</span>
            </div>
            {topClvCustomers.length > 0 && (
              <div className="mt-3 pt-3 border-t border-neutral-800 space-y-2">
                <p className="text-xs font-medium text-neutral-400">Top 5 客户 CLV</p>
                {topClvCustomers.map((item, i) => (
                  <div key={i} className="flex items-center justify-between">
                    <span className="text-xs text-neutral-300">{String(item.name || item.segment || item.customer_id || `客户 ${i + 1}`)}</span>
                    <span className="text-xs text-neutral-200 font-semibold">${item.clv || item.value || '-'}</span>
                  </div>
                ))}
              </div>
            )}
            {topClvCustomers.length === 0 && !avgClv && (
              <EmptyState title="暂无CLV数据" description="加载数据后自动计算" />
            )}
          </div>
        </div>
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
          <div className="flex gap-2">
            {tabs.map((tab) => (
              <button key={tab.key} onClick={() => setActiveTab(tab.key)} className={`flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${activeTab === tab.key ? 'bg-brand-500/15 text-brand-400' : 'text-neutral-400 hover:text-neutral-200'}`}>
                <tab.icon size={14} /> {tab.label}
              </button>
            ))}
          </div>
          <button onClick={handleAnalyze} disabled={toolLoading} className="flex items-center gap-1 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50">
            {toolLoading ? '分析中...' : '开始分析'}
          </button>
        </div>
        {renderDeepContent()}
      </div>
    </motion.div>
  );
}
