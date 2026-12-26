import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Target, TrendingUp, DollarSign, BarChart3, GitBranch, ArrowRight, ChevronDown, ChevronUp } from 'lucide-react';
import { useAppStore } from '../store';
import api from '../services/api';
import StatCard from '../components/StatCard';
import EmptyState from '../components/EmptyState';
import PieChart from '../components/charts/PieChart';
import BarChart from '../components/charts/BarChart';

type AttributionModel = 'first_touch' | 'last_touch' | 'linear' | 'time_decay' | 'position_based' | 'shapley' | 'markov';

interface AttributionResult {
  model: string;
  total_conversions: number;
  total_revenue: number;
  channels: number;
  attribution: Record<string, {
    conversions: number;
    revenue: number;
    weight: number;
    attributed_revenue: number;
  }>;
}

interface ChannelPerformance {
  touchpoints: number;
  campaigns: number;
  total_cost: number;
  converting_users: number;
  attributed_revenue: number;
  roi: number;
}

interface TouchpointPath {
  user_id: string;
  touchpoints: Array<{
    id: string;
    user_id: string;
    touchpoint_type: string;
    channel: string;
    campaign_id: string;
    timestamp: string;
    cost: number;
    metadata: Record<string, unknown>;
  }>;
  conversions: Array<{
    id: string;
    user_id: string;
    conversion_type: string;
    value: number;
    timestamp: string;
    product_id: string;
    metadata: Record<string, unknown>;
  }>;
  path_length: number;
  has_conversion: boolean;
}

const MODEL_NAMES: Record<AttributionModel, string> = {
  first_touch: '首次触点',
  last_touch: '末次触点',
  linear: '线性',
  time_decay: '时间衰减',
  position_based: '位置归因',
  shapley: 'Shapley值',
  markov: '马尔可夫链',
};

const MODEL_DESCRIPTIONS: Record<AttributionModel, string> = {
  first_touch: '100% 归因于用户首次接触的渠道',
  last_touch: '100% 归因于转化前最后接触的渠道',
  linear: '平均分配给所有触点渠道',
  time_decay: '越靠近转化的触点权重越高',
  position_based: '首次和末次各 40%，中间触点平分 20%',
  shapley: '基于博弈论的公平分配方法',
  markov: '基于状态转移概率的归因方法',
};

const MODEL_CATEGORIES: Record<AttributionModel, 'basic' | 'advanced'> = {
  first_touch: 'basic',
  last_touch: 'basic',
  linear: 'basic',
  time_decay: 'basic',
  position_based: 'basic',
  shapley: 'advanced',
  markov: 'advanced',
};

export default function AttributionPage() {
  const { addToast } = useAppStore();
  const [selectedModel, setSelectedModel] = useState<AttributionModel>('position_based');
  const [showModelSelector, setShowModelSelector] = useState(false);
  const [activeTab, setActiveTab] = useState<'overview' | 'comparison' | 'paths' | 'performance'>('overview');
  const [loading, setLoading] = useState(false);
  const [attributionData, setAttributionData] = useState<AttributionResult | null>(null);
  const [comparisonData, setComparisonData] = useState<Record<string, AttributionResult> | null>(null);
  const [pathsData, setPathsData] = useState<TouchpointPath[]>([]);
  const [performanceData, setPerformanceData] = useState<Record<string, ChannelPerformance> | null>(null);
  const [dateRange, _setDateRange] = useState<{ start: string; end: string }>({ start: '', end: '' });

  useEffect(() => {
    fetchAttributionData();
  }, [selectedModel]);

  const fetchAttributionData = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = { model: selectedModel };
      if (dateRange.start) params.start_date = dateRange.start;
      if (dateRange.end) params.end_date = dateRange.end;

      const [attributionRes, performanceRes] = await Promise.all([
        api.get('/attribution/overall', { params }).then(r => r.data).catch(() => null),
        api.get('/attribution/channels/performance', { params }).then(r => r.data).catch(() => null),
      ]);

      setAttributionData(attributionRes);
      setPerformanceData(performanceRes?.performance || null);
    } catch (error) {
      console.error('Failed to fetch attribution data:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchComparisonData = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (dateRange.start) params.start_date = dateRange.start;
      if (dateRange.end) params.end_date = dateRange.end;

      const res = await api.get('/attribution/compare', { params });
      setComparisonData(res.data.comparison);
    } catch (error) {
      console.error('Failed to fetch comparison data:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchPathsData = async () => {
    setLoading(true);
    try {
      const params: Record<string, string | number> = { limit: 50 };
      if (dateRange.start) params.start_date = dateRange.start;
      if (dateRange.end) params.end_date = dateRange.end;

      const res = await api.get('/attribution/paths', { params });
      setPathsData(res.data.paths || []);
    } catch (error) {
      console.error('Failed to fetch paths data:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'comparison') {
      fetchComparisonData();
    } else if (activeTab === 'paths') {
      fetchPathsData();
    }
  }, [activeTab]);

  const totalRevenue = attributionData?.total_revenue || 0;
  const totalConversions = attributionData?.total_conversions || 0;
  const channelCount = attributionData?.channels || 0;
  const attribution = attributionData?.attribution || {};

  const pieChartData = Object.entries(attribution).map(([channel, data]) => ({
    name: channel,
    value: Math.round(data.weight * 1000) / 10,
    revenue: data.attributed_revenue,
  }));

  const barChartData = Object.entries(attribution)
    .sort((a, b) => b[1].weight - a[1].weight)
    .map(([channel, data]) => ({
      name: channel.slice(0, 12),
      '权重 %': Math.round(data.weight * 100),
      '收入': data.attributed_revenue,
      '转化': data.conversions,
    }));

  const handleModelSelect = (model: AttributionModel) => {
    setSelectedModel(model);
    setShowModelSelector(false);
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-neutral-100">归因分析</h2>
          <p className="text-xs text-neutral-400 mt-1">分析各渠道对用户转化的贡献度</p>
        </div>
        <div className="relative">
          <button
            onClick={() => setShowModelSelector(!showModelSelector)}
            className="flex items-center gap-2 px-4 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm hover:bg-neutral-700 transition-colors"
          >
            <Target size={16} className="text-brand-400" />
            {MODEL_NAMES[selectedModel]} 归因
            {showModelSelector ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </button>
          {showModelSelector && (
            <motion.div
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              className="absolute right-0 top-full mt-2 w-72 bg-neutral-800 border border-neutral-700 rounded-lg shadow-xl z-10 max-h-96 overflow-y-auto"
            >
              <div className="p-2">
                <p className="text-xs text-neutral-500 px-2 py-1">基础模型</p>
                {(Object.keys(MODEL_NAMES) as AttributionModel[])
                  .filter((model) => MODEL_CATEGORIES[model] === 'basic')
                  .map((model) => (
                    <button
                      key={model}
                      onClick={() => handleModelSelect(model)}
                      className={`w-full text-left px-3 py-2 rounded hover:bg-neutral-700 transition-colors ${
                        selectedModel === model ? 'bg-brand-500/10' : ''
                      }`}
                    >
                      <p className="text-sm font-medium text-neutral-200">{MODEL_NAMES[model]}</p>
                      <p className="text-xs text-neutral-400 mt-0.5">{MODEL_DESCRIPTIONS[model]}</p>
                    </button>
                  ))}
                
                <div className="border-t border-neutral-700 my-2" />
                <p className="text-xs text-neutral-500 px-2 py-1">高级模型</p>
                {(Object.keys(MODEL_NAMES) as AttributionModel[])
                  .filter((model) => MODEL_CATEGORIES[model] === 'advanced')
                  .map((model) => (
                    <button
                      key={model}
                      onClick={() => handleModelSelect(model)}
                      className={`w-full text-left px-3 py-2 rounded hover:bg-neutral-700 transition-colors ${
                        selectedModel === model ? 'bg-brand-500/10' : ''
                      }`}
                    >
                      <p className="text-sm font-medium text-neutral-200 flex items-center gap-2">
                        {MODEL_NAMES[model]}
                        <span className="text-xs px-1.5 py-0.5 bg-purple-500/20 text-purple-400 rounded">高级</span>
                      </p>
                      <p className="text-xs text-neutral-400 mt-0.5">{MODEL_DESCRIPTIONS[model]}</p>
                    </button>
                  ))}
              </div>
            </motion.div>
          )}
        </div>
      </div>

      {/* Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard
          title="总收入"
          value={`¥${totalRevenue.toFixed(2)}`}
          icon={DollarSign}
          color="text-success-400"
          bgColor="bg-success-500/15"
        />
        <StatCard
          title="总转化"
          value={totalConversions.toString()}
          icon={Target}
          color="text-brand-400"
          bgColor="bg-brand-500/15"
        />
        <StatCard
          title="渠道数"
          value={channelCount.toString()}
          icon={BarChart3}
          color="text-info-400"
          bgColor="bg-info-500/15"
        />
        <StatCard
          title="归因模型"
          value={MODEL_NAMES[selectedModel]}
          icon={GitBranch}
          color="text-warning-400"
          bgColor="bg-warning-500/15"
        />
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-neutral-800/50 p-1 rounded-lg">
        {[
          { id: 'overview' as const, label: '概览' },
          { id: 'comparison' as const, label: '模型对比' },
          { id: 'paths' as const, label: '触点路径' },
          { id: 'performance' as const, label: '渠道表现' },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex-1 px-4 py-2 text-sm font-medium rounded-md transition-colors ${
              activeTab === tab.id
                ? 'bg-neutral-700 text-neutral-100'
                : 'text-neutral-400 hover:text-neutral-200'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {loading ? (
        <div className="flex items-center justify-center h-64">
          <div className="text-neutral-500 animate-pulse">加载中...</div>
        </div>
      ) : (
        <>
          {/* Overview Tab */}
          {activeTab === 'overview' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <div className="lg:col-span-2 space-y-4">
                {/* Channel Attribution Bar Chart */}
                <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                  <div className="p-4 border-b border-neutral-800">
                    <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                      <BarChart3 size={16} className="text-brand-400" />
                      渠道贡献度分析
                    </h3>
                  </div>
                  {pieChartData.length === 0 ? (
                    <EmptyState
                      title="暂无归因数据"
                      description="请先记录用户触点和转化事件"
                      actionLabel="查看文档"
                      onAction={() => addToast({ type: 'reminder', title: '提示', message: '使用 API 记录触点和转化数据' })}
                    />
                  ) : (
                    <div className="p-4">
                      <BarChart
                        data={barChartData}
                        bars={[
                          { key: '权重 %', color: '#3b82f6', name: '权重 %' },
                        ]}
                      />
                    </div>
                  )}
                </div>

                {/* Attribution Detail Table */}
                <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                  <div className="p-4 border-b border-neutral-800">
                    <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                      <Target size={16} className="text-info-400" />
                      归因详细数据
                    </h3>
                  </div>
                  {Object.keys(attribution).length === 0 ? (
                    <div className="p-8 text-center text-neutral-500 text-sm">暂无数据</div>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="border-b border-neutral-800">
                            <th className="text-left p-3 text-neutral-400 font-medium">渠道</th>
                            <th className="text-right p-3 text-neutral-400 font-medium">权重</th>
                            <th className="text-right p-3 text-neutral-400 font-medium">转化数</th>
                            <th className="text-right p-3 text-neutral-400 font-medium">归因收入</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-neutral-800">
                          {Object.entries(attribution)
                            .sort((a, b) => b[1].weight - a[1].weight)
                            .map(([channel, data]) => (
                              <tr key={channel} className="hover:bg-neutral-800/50">
                                <td className="p-3 text-neutral-200">{channel}</td>
                                <td className="p-3 text-right text-brand-400 font-medium">{(data.weight * 100).toFixed(1)}%</td>
                                <td className="p-3 text-right text-neutral-300">{data.conversions}</td>
                                <td className="p-3 text-right text-success-400">¥{data.attributed_revenue.toFixed(2)}</td>
                              </tr>
                            ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>

              {/* Pie Chart */}
              <div className="space-y-4">
                <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                  <div className="p-4 border-b border-neutral-800">
                    <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                      <TrendingUp size={16} className="text-warning-400" />
                      渠道贡献占比
                    </h3>
                  </div>
                  {pieChartData.length === 0 ? (
                    <div className="p-8 text-center text-neutral-500 text-sm">暂无数据</div>
                  ) : (
                    <div className="p-4">
                      <PieChart data={pieChartData} />
                    </div>
                  )}
                </div>

                {/* Model Info */}
                <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                  <div className="p-4 border-b border-neutral-800">
                    <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                      <GitBranch size={16} className="text-info-400" />
                      当前模型说明
                    </h3>
                  </div>
                  <div className="p-4">
                    <p className="text-sm font-medium text-neutral-200">{MODEL_NAMES[selectedModel]}归因</p>
                    <p className="text-xs text-neutral-400 mt-2">{MODEL_DESCRIPTIONS[selectedModel]}</p>
                    <div className="mt-4 p-3 bg-info-500/5 border border-info-500/20 rounded-lg">
                      <p className="text-xs font-medium text-info-700">适用场景</p>
                      <p className="text-xs text-neutral-400 mt-1">
                        {selectedModel === 'first_touch' && '适合分析渠道拉新能力'}
                        {selectedModel === 'last_touch' && '适合分析最终转化渠道'}
                        {selectedModel === 'linear' && '适合简单平均分配场景'}
                        {selectedModel === 'time_decay' && '适合重视近期触点的场景'}
                        {selectedModel === 'position_based' && '适合兼顾首尾触点的场景'}
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Comparison Tab */}
          {activeTab === 'comparison' && (
            <div className="space-y-4">
              <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                <div className="p-4 border-b border-neutral-800">
                  <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                    <BarChart3 size={16} className="text-brand-400" />
                    归因模型对比
                  </h3>
                </div>
                {!comparisonData || Object.keys(comparisonData).length === 0 ? (
                  <EmptyState title="暂无对比数据" description="加载不同归因模型的结果进行对比" />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-neutral-800">
                          <th className="text-left p-3 text-neutral-400 font-medium">归因模型</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">总收入</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">总转化</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">渠道数</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-neutral-800">
                        {Object.entries(comparisonData).map(([model, data]) => (
                          <tr key={model} className="hover:bg-neutral-800/50">
                            <td className="p-3 text-neutral-200 font-medium">
                              {MODEL_NAMES[model as AttributionModel] || model}
                            </td>
                            <td className="p-3 text-right text-success-400">¥{(data.total_revenue || 0).toFixed(2)}</td>
                            <td className="p-3 text-right text-neutral-300">{data.total_conversions || 0}</td>
                            <td className="p-3 text-right text-neutral-300">{data.channels || 0}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Channel Comparison */}
              {comparisonData && Object.keys(comparisonData).length > 0 && (
                <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                  <div className="p-4 border-b border-neutral-800">
                    <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                      <Target size={16} className="text-info-400" />
                      各渠道归因权重对比
                    </h3>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-neutral-800">
                          <th className="text-left p-3 text-neutral-400 font-medium">渠道</th>
                          {(Object.keys(MODEL_NAMES) as AttributionModel[]).map((model) => (
                            <th key={model} className="text-right p-3 text-neutral-400 font-medium">
                              {MODEL_NAMES[model]}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-neutral-800">
                        {Object.keys(comparisonData['position_based']?.attribution || {}).map((channel) => (
                          <tr key={channel} className="hover:bg-neutral-800/50">
                            <td className="p-3 text-neutral-200 font-medium">{channel}</td>
                            {(Object.keys(MODEL_NAMES) as AttributionModel[]).map((model) => {
                              const weight = comparisonData[model]?.attribution?.[channel]?.weight || 0;
                              return (
                                <td key={model} className="p-3 text-right text-brand-400">
                                  {(weight * 100).toFixed(1)}%
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Paths Tab */}
          {activeTab === 'paths' && (
            <div className="space-y-4">
              <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                <div className="p-4 border-b border-neutral-800">
                  <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                    <GitBranch size={16} className="text-brand-400" />
                    用户触点路径
                  </h3>
                </div>
                {pathsData.length === 0 ? (
                  <EmptyState title="暂无触点路径" description="记录用户触点后查看转化路径" />
                ) : (
                  <div className="divide-y divide-neutral-800">
                    {pathsData.slice(0, 20).map((path) => (
                      <div key={path.user_id} className="p-4 hover:bg-neutral-800/30 transition-colors">
                        <div className="flex items-center justify-between mb-2">
                          <p className="text-sm font-medium text-neutral-200">
                            用户: {path.user_id.slice(0, 16)}...
                          </p>
                          <div className="flex items-center gap-2">
                            <span className="text-xs text-neutral-400">{path.path_length} 个触点</span>
                            {path.has_conversion && (
                              <span className="text-xs px-2 py-0.5 bg-success-500/15 text-success-400 rounded">
                                已转化
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="flex items-center gap-1 flex-wrap">
                          {path.touchpoints.map((tp, idx) => (
                            <div key={tp.id} className="flex items-center gap-1">
                              <span className="px-2 py-1 bg-neutral-700 text-xs rounded text-neutral-300">
                                {tp.channel}
                              </span>
                              {idx < path.touchpoints.length - 1 && (
                                <ArrowRight size={12} className="text-neutral-500" />
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Performance Tab */}
          {activeTab === 'performance' && (
            <div className="space-y-4">
              <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
                <div className="p-4 border-b border-neutral-800">
                  <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                    <TrendingUp size={16} className="text-success-400" />
                    渠道 ROI 分析
                  </h3>
                </div>
                {!performanceData || Object.keys(performanceData).length === 0 ? (
                  <EmptyState title="暂无渠道表现数据" description="记录触点和转化数据后查看渠道表现" />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-neutral-800">
                          <th className="text-left p-3 text-neutral-400 font-medium">渠道</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">触点</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">活动</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">转化用户</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">成本</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">收入</th>
                          <th className="text-right p-3 text-neutral-400 font-medium">ROI</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-neutral-800">
                        {Object.entries(performanceData)
                          .sort((a, b) => b[1].roi - a[1].roi)
                          .map(([channel, data]) => (
                            <tr key={channel} className="hover:bg-neutral-800/50">
                              <td className="p-3 text-neutral-200 font-medium">{channel}</td>
                              <td className="p-3 text-right text-neutral-300">{data.touchpoints}</td>
                              <td className="p-3 text-right text-neutral-300">{data.campaigns}</td>
                              <td className="p-3 text-right text-neutral-300">{data.converting_users}</td>
                              <td className="p-3 text-right text-danger-400">¥{data.total_cost.toFixed(2)}</td>
                              <td className="p-3 text-right text-success-400">¥{data.attributed_revenue.toFixed(2)}</td>
                              <td className={`p-3 text-right font-medium ${
                                data.roi > 100 ? 'text-success-400' : data.roi > 0 ? 'text-warning-400' : 'text-danger-400'
                              }`}>
                                {data.roi.toFixed(1)}%
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
