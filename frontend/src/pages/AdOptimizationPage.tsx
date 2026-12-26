import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Zap, TrendingUp, DollarSign, Target, Plus, X, Download } from 'lucide-react';
import { useAppStore } from '../store';
import { adOptimizationAPI, exportAPI, default as api } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';
import LineChart from '../components/charts/LineChart';
import type { AdCampaign } from '../types';

export default function AdOptimizationPage() {
  const { selectedCampaign, setSelectedCampaign, addToast } = useAppStore();
  const [campaigns, setCampaigns] = useState<AdCampaign[]>([]);
  const [stats, setStats] = useState({ total_campaigns: 0, active_campaigns: 0, total_spend: 0, avg_acos: 0, avg_roas: 0 });
  const [campaignChart, setCampaignChart] = useState<any[]>([]);
  const [showNewCampaign, setShowNewCampaign] = useState(false);
  const [newCampaign, setNewCampaign] = useState({ name: '', platform: '', budget: 0, startDate: '' });
  const [negativeKeyword, setNegativeKeyword] = useState('');
  const [showNegativeKeyword, setShowNegativeKeyword] = useState(false);
  const [_loading, setLoading] = useState(false);
  const [showExport, setShowExport] = useState(false);

  useEffect(() => {
    Promise.all([
      adOptimizationAPI.getCampaigns().catch(() => []),
      adOptimizationAPI.getStats().catch(() => ({ total_campaigns: 0, active_campaigns: 0, total_spend: 0, avg_acos: 0, avg_roas: 0 })),
    ]).then(async ([c, st]) => {
      // 为每个 campaign 获取真实 metrics
      const campaignsWithMetrics = await Promise.all(
        (c || []).map(async (campaign: AdCampaign) => {
          try {
            const metrics = await adOptimizationAPI.getMetrics(campaign.id);
            const m = Array.isArray(metrics) ? metrics[0] : metrics;
            return {
              ...campaign,
              acos: m?.acos || 0,
              roas: m?.roas || 0,
              spend: m?.spend || 0,
            };
          } catch {
            return { ...campaign, acos: 0, roas: 0, spend: 0 };
          }
        })
      );
      setCampaigns(campaignsWithMetrics);
      setStats(st);
      setLoading(false);
      if (campaignsWithMetrics.length > 0) {
        api.get(`/ad-optimization/campaigns/${campaignsWithMetrics[0].id}/chart`)
          .then((r) => r.data)
          .then(setCampaignChart)
          .catch(() => setCampaignChart([]));
      }
    });
  }, []);

  const handleCreateCampaign = () => {
    if (!newCampaign.name.trim()) return;
    adOptimizationAPI.createCampaign(newCampaign.name, newCampaign.platform, newCampaign.budget, newCampaign.startDate).then(() => {
      setNewCampaign({ name: '', platform: '', budget: 0, startDate: '' });
      setShowNewCampaign(false);
      adOptimizationAPI.getCampaigns().then(setCampaigns);
      addToast({ type: 'action', title: '广告活动已创建', message: `${newCampaign.name} 已开始投放` });
    }).catch(() => setShowNewCampaign(false));
  };

  const handleAddNegativeKeyword = () => {
    if (!negativeKeyword.trim() || !selectedCampaign) return;
    adOptimizationAPI.addNegativeKeyword(selectedCampaign, negativeKeyword).then(() => {
      setNegativeKeyword('');
      setShowNegativeKeyword(false);
      addToast({ type: 'action', title: '否定词已添加', message: `"${negativeKeyword}" 已加入否定词列表` });
    }).catch(() => setShowNegativeKeyword(false));
  };

  const handleExport = async (format: string) => {
    setShowExport(false);
    try {
      // 广告活动页无专用导出 API，复用 orders 导出（最接近广告活动数据）
      const data = await exportAPI.orders(format, 'all', 'all', 30);
      const content = format === 'csv' ? data : JSON.stringify(data, null, 2);
      const blob = new Blob([content], { type: format === 'csv' ? 'text/csv' : 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `ad-campaigns.${format}`;
      a.click();
      URL.revokeObjectURL(url);
      addToast({ type: 'action', title: '导出成功', message: `数据已导出为 ${format.toUpperCase()}` });
    } catch {
      addToast({ type: 'alert', title: '导出失败', message: '请稍后重试' });
    }
  };

  const getAcosColor = (acos: number) => {
    if (acos < 25) return 'text-success-500';
    if (acos < 40) return 'text-warning-400';
    return 'text-danger-400';
  };

  const getRoasColor = (roas: number) => {
    if (roas > 4) return 'text-success-500';
    if (roas > 2) return 'text-warning-400';
    return 'text-danger-400';
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="活跃活动" value={stats.active_campaigns || 0} icon={Zap} color="text-warning-400" bgColor="bg-warning-500/15" />
        <StatCard title="总花费" value={`$${(stats.total_spend || 0).toFixed(2)}`} icon={DollarSign} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="平均 ACOS" value={`${(stats.avg_acos || 0) > 0 ? (stats.avg_acos || 0).toFixed(1) : '0.0'}%`} icon={Target} color={getAcosColor(stats.avg_acos || 0)} bgColor="bg-neutral-800/10" />
        <StatCard title="平均 ROAS" value={`${(stats.avg_roas || 0) > 0 ? (stats.avg_roas || 0).toFixed(2) : '0.00'}`} icon={TrendingUp} color={getRoasColor(stats.avg_roas || 0)} bgColor="bg-neutral-800/10" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <Zap size={16} className="text-warning-400" />
                广告活动
              </h3>
              <div className="flex items-center gap-2">
                <div className="relative">
                  <button onClick={() => setShowExport(!showExport)} className="flex items-center gap-1 px-3 py-1.5 bg-neutral-800 text-neutral-300 text-xs font-medium rounded-lg hover:bg-neutral-700 transition-colors">
                    <Download size={14} /> 导出
                  </button>
                  {showExport && (
                    <div className="absolute right-0 top-full mt-1 bg-neutral-800 border border-neutral-700 rounded-lg shadow-xl z-10 py-1 min-w-[100px]">
                      <button onClick={() => handleExport('csv')} className="w-full px-3 py-1.5 text-xs text-neutral-300 hover:bg-neutral-700 text-left">CSV</button>
                      <button onClick={() => handleExport('json')} className="w-full px-3 py-1.5 text-xs text-neutral-300 hover:bg-neutral-700 text-left">JSON</button>
                    </div>
                  )}
                </div>
                <button onClick={() => setShowNewCampaign(!showNewCampaign)} className="flex items-center gap-1 px-3 py-1.5 bg-warning-500/15 text-warning-600 text-xs font-medium rounded-lg hover:bg-warning-500/20 transition-colors">
                  <Plus size={14} /> 创建活动
                </button>
              </div>
            </div>
            {showNewCampaign && (
              <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="p-4 border-b border-neutral-800 bg-neutral-800/50 space-y-2">
                <input type="text" value={newCampaign.name} onChange={(e) => setNewCampaign({ ...newCampaign, name: e.target.value })} placeholder="活动名称" className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                <div className="grid grid-cols-3 gap-2">
                  <input type="text" value={newCampaign.platform} onChange={(e) => setNewCampaign({ ...newCampaign, platform: e.target.value })} placeholder="平台" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                  <input type="number" value={newCampaign.budget || ''} onChange={(e) => setNewCampaign({ ...newCampaign, budget: parseFloat(e.target.value) || 0 })} placeholder="预算" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                  <input type="date" value={newCampaign.startDate} onChange={(e) => setNewCampaign({ ...newCampaign, startDate: e.target.value })} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                </div>
                <div className="flex justify-end gap-2">
                  <button onClick={() => setShowNewCampaign(false)} className="px-4 py-2 text-sm text-neutral-300 hover:text-neutral-200 transition-colors">取消</button>
                  <button onClick={handleCreateCampaign} className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">创建</button>
                </div>
              </motion.div>
            )}
            {campaigns.length === 0 ? (
              <EmptyState title="暂无广告活动" description="创建第一个广告活动开始投放" actionLabel="创建活动" onAction={() => setShowNewCampaign(true)} />
            ) : (
              <div className="divide-y divide-neutral-800">
                {campaigns.map((campaign) => (
                  <button
                    key={campaign.id}
                    onClick={() => setSelectedCampaign(selectedCampaign === campaign.id ? null : campaign.id)}
                    className={`w-full text-left p-4 hover:bg-neutral-800 transition-colors ${selectedCampaign === campaign.id ? 'bg-warning-500/5' : ''}`}
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-sm font-medium text-neutral-100">{campaign.name}</p>
                        <p className="text-xs text-neutral-400">{campaign.platform} · 预算 ${campaign.budget}</p>
                      </div>
                      <div className="flex items-center gap-3">
                        <div className="text-right">
                          <p className={`text-sm font-semibold ${getAcosColor(campaign.acos || 0)}`}>
                            ACOS {(campaign.acos || 0).toFixed(1)}%
                          </p>
                          <p className="text-xs text-neutral-500">ROAS {(campaign.roas || 0).toFixed(2)}</p>
                        </div>
                        <StatusBadge status={campaign.status} />
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <X size={16} className="text-danger-400" />
                否定词管理
              </h3>
              <button onClick={() => setShowNegativeKeyword(!showNegativeKeyword)} className="text-xs text-brand-400 hover:text-brand-700">
                {showNegativeKeyword ? '收起' : '展开'}
              </button>
            </div>
            {showNegativeKeyword && (
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="p-4 space-y-2">
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={negativeKeyword}
                    onChange={(e) => setNegativeKeyword(e.target.value)}
                    placeholder="输入否定词..."
                    className="flex-1 px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30"
                    onKeyDown={(e) => e.key === 'Enter' && handleAddNegativeKeyword()}
                  />
                  <button onClick={handleAddNegativeKeyword} disabled={!selectedCampaign || !negativeKeyword.trim()} className="px-3 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors disabled:opacity-50 disabled:cursor-not-allowed">添加</button>
                </div>
                <p className="text-xs text-neutral-500">请先选择一个广告活动</p>
              </motion.div>
            )}
          </div>

          {campaignChart.length > 0 && (
            <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
              <div className="p-4 border-b border-neutral-800">
                <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                  <TrendingUp size={16} className="text-info-400" />
                  ACOS/ROAS 趋势
                </h3>
              </div>
              <div className="p-4">
                <LineChart
                  data={campaignChart}
                  lines={[
                    { key: 'ACOS', color: '#ef4444', name: 'ACOS' },
                    { key: 'ROAS', color: '#22c55e', name: 'ROAS' },
                  ]}
                />
              </div>
            </div>
          )}

          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <Target size={16} className="text-brand-400" />
                优化建议
              </h3>
            </div>
            <div className="p-4 space-y-3">
              <div className="p-3 bg-warning-500/5 border border-warning-500/20 rounded-lg">
                <p className="text-xs font-medium text-warning-700">ACOS 偏高</p>
                <p className="text-xs text-neutral-400 mt-1">建议检查关键词匹配度，添加更多否定词</p>
              </div>
              <div className="p-3 bg-success-500/5 border border-success-500/20 rounded-lg">
                <p className="text-xs font-medium text-success-700">预算利用率良好</p>
                <p className="text-xs text-neutral-400 mt-1">当前预算分配合理，可考虑适当增加</p>
              </div>
              <div className="p-3 bg-info-500/5 border border-info-500/20 rounded-lg">
                <p className="text-xs font-medium text-info-700">CTR 低于行业平均</p>
                <p className="text-xs text-neutral-400 mt-1">建议优化广告素材和标题</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
