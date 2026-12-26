import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  BarChart3, TrendingUp, Loader2, RefreshCw, Gauge, Target, Sparkles, Database,
} from 'lucide-react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  Cell,
} from 'recharts';
import { benchmarkAPI } from '../services/api';
import { useAppStore } from '../store';
import type { IndustryBenchmark, BenchmarkComparison } from '../types';

const VERDICT_LABELS: Record<string, { label: string; color: string }> = {
  below_p25: { label: '低于 p25(明显落后)', color: 'text-red-600 dark:text-red-400' },
  below_median: { label: '低于中位数(有提升空间)', color: 'text-amber-600 dark:text-amber-400' },
  above_median: { label: '高于中位数(行业平均之上)', color: 'text-emerald-600 dark:text-emerald-400' },
  above_p75: { label: '高于 p75(优秀)', color: 'text-emerald-700 dark:text-emerald-300' },
  above_p90: { label: '高于 p90(行业领先)', color: 'text-indigo-600 dark:text-indigo-400' },
  no_data: { label: '数据不足(sample_size < 30)', color: 'text-gray-500 dark:text-gray-400' },
};

const METRICS = ['ctr', 'cvr', 'acos', 'roas', 'cpc'];
const REGIONS = ['global', 'us', 'uk', 'de', 'jp', 'sea', 'es'];
const TIME_BUCKETS = ['daily', 'weekly', 'monthly', 'Q1', 'Q2', 'Q3', 'Q4', 'prime_day'];

export default function BenchmarkPage() {
  const [benchmarks, setBenchmarks] = useState<IndustryBenchmark[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [aggregating, setAggregating] = useState(false);

  // 对比查询参数
  const [categoryL3, setCategoryL3] = useState('');
  const [metricName, setMetricName] = useState('ctr');
  const [region, setRegion] = useState('global');
  const [timeBucket, setTimeBucket] = useState('monthly');
  const [myValue, setMyValue] = useState('');
  const [comparison, setComparison] = useState<BenchmarkComparison | null>(null);
  const [comparing, setComparing] = useState(false);

  const addToast = useAppStore((s) => s.addToast);

  const loadInitial = useCallback(async () => {
    setLoading(true);
    try {
      const [listRes, catsRes] = await Promise.all([
        benchmarkAPI.list('', '', '', 100).catch(() => null),
        benchmarkAPI.categories().catch(() => null),
      ]);
      if (listRes?.success && listRes.data) {
        setBenchmarks(listRes.data);
      }
      if (catsRes?.success && catsRes.data) {
        setCategories(catsRes.data);
        if (catsRes.data.length > 0 && !categoryL3) {
          setCategoryL3(catsRes.data[0]);
        }
      }
    } catch (err) {
      console.error('Benchmark init failed:', err);
    } finally {
      setLoading(false);
    }
  }, [categoryL3]);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  const handleCompare = async () => {
    const value = parseFloat(myValue);
    if (isNaN(value) || !categoryL3 || !metricName) {
      addToast({ type: 'alert', title: '参数缺失', message: '请输入数值并选择类目与指标' });
      return;
    }
    setComparing(true);
    try {
      const res = await benchmarkAPI.compare(value, categoryL3, metricName, region, timeBucket);
      if (res?.success && res.data) {
        setComparison(res.data);
      } else {
        addToast({ type: 'alert', title: '查询失败', message: '无对应基准数据' });
      }
    } catch (err) {
      console.error('Compare failed:', err);
      addToast({ type: 'alert', title: '对比失败', message: '请稍后重试' });
    } finally {
      setComparing(false);
    }
  };

  const handleAggregate = async () => {
    setAggregating(true);
    try {
      const res = await benchmarkAPI.aggregate();
      if (res?.success) {
        addToast({
          type: 'action',
          title: '聚合完成',
          message: `已聚合 ${res.data?.aggregated_count || 0} 条基准线`,
        });
        loadInitial();
      } else {
        addToast({ type: 'alert', title: '聚合失败', message: res?.data?.error || '未知错误' });
      }
    } catch (err) {
      console.error('Aggregate failed:', err);
      addToast({ type: 'alert', title: '聚合失败', message: '请稍后重试' });
    } finally {
      setAggregating(false);
    }
  };

  // 对比图表数据
  const chartData = comparison ? [
    { name: '本店', value: comparison.value, fill: '#6366f1' },
    { name: 'p25', value: comparison.p25 ?? 0, fill: '#fbbf24' },
    { name: 'p50', value: comparison.p50 ?? 0, fill: '#10b981' },
    { name: 'p75', value: comparison.p75 ?? 0, fill: '#06b6d4' },
    { name: 'p90', value: comparison.p90 ?? 0, fill: '#8b5cf6' },
  ] : [];

  return (
    <div className="min-h-full bg-neutral-950 p-4 md:p-6 text-neutral-100 [&_.bg-white]:!bg-neutral-900 [&_.bg-gray-50]:!bg-neutral-950 [&_.bg-gray-800]:!bg-neutral-900 [&_.bg-gray-900]:!bg-neutral-950 [&_.text-gray-900]:!text-neutral-100 [&_.text-gray-800]:!text-neutral-200 [&_.text-gray-700]:!text-neutral-300 [&_.text-gray-600]:!text-neutral-400 [&_.text-gray-500]:!text-neutral-500 [&_.border-gray-100]:!border-neutral-800 [&_.border-gray-200]:!border-neutral-800 [&_.border-gray-300]:!border-neutral-700 [&_.border-gray-700]:!border-neutral-800">
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="max-w-7xl mx-auto"
      >
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <BarChart3 className="w-8 h-8 text-emerald-600 dark:text-emerald-400" />
            <div>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">行业基准对比</h1>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                三级类目 × 地域 × 时段 × 指标 · v2.1.0 数据飞轮
              </p>
            </div>
          </div>
          <button
            onClick={handleAggregate}
            disabled={aggregating}
            className="flex items-center gap-2 px-3 py-2 text-sm bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 disabled:opacity-50"
          >
            {aggregating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            手动聚合
          </button>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          <StatCard label="基准线总数" value={benchmarks.length} icon={<Database className="w-5 h-5" />} color="emerald" />
          <StatCard label="类目数" value={categories.length} icon={<Target className="w-5 h-5" />} color="indigo" />
          <StatCard
            label="指标数"
            value={new Set(benchmarks.map((b) => b.metric_name)).size}
            icon={<Gauge className="w-5 h-5" />}
            color="amber"
          />
          <StatCard
            label="地域数"
            value={new Set(benchmarks.map((b) => b.region)).size}
            icon={<TrendingUp className="w-5 h-5" />}
            color="purple"
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* 对比查询 */}
          <div className="lg:col-span-1 bg-white dark:bg-gray-800 rounded-xl p-5 shadow-sm border border-gray-100 dark:border-gray-700">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">本店 vs 行业基准</h2>

            <div className="space-y-3">
              <div>
                <label className="text-xs text-gray-500 dark:text-gray-400">三级类目</label>
                <select
                  value={categoryL3}
                  onChange={(e) => setCategoryL3(e.target.value)}
                  className="w-full mt-1 px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
                >
                  {categories.length === 0 && <option value="">暂无类目(请先聚合)</option>}
                  {categories.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs text-gray-500 dark:text-gray-400">指标</label>
                <select
                  value={metricName}
                  onChange={(e) => setMetricName(e.target.value)}
                  className="w-full mt-1 px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
                >
                  {METRICS.map((m) => (
                    <option key={m} value={m}>{m.toUpperCase()}</option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-xs text-gray-500 dark:text-gray-400">地域</label>
                  <select
                    value={region}
                    onChange={(e) => setRegion(e.target.value)}
                    className="w-full mt-1 px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
                  >
                    {REGIONS.map((r) => (
                      <option key={r} value={r}>{r}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-xs text-gray-500 dark:text-gray-400">时段</label>
                  <select
                    value={timeBucket}
                    onChange={(e) => setTimeBucket(e.target.value)}
                    className="w-full mt-1 px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
                  >
                    {TIME_BUCKETS.map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="text-xs text-gray-500 dark:text-gray-400">本店指标值</label>
                <input
                  value={myValue}
                  onChange={(e) => setMyValue(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleCompare()}
                  placeholder="例如:2.1"
                  type="number"
                  step="0.01"
                  className="w-full mt-1 px-3 py-2 text-sm bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg text-gray-900 dark:text-white"
                />
              </div>

              <button
                onClick={handleCompare}
                disabled={comparing}
                className="w-full px-4 py-2 text-sm bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 disabled:opacity-50"
              >
                {comparing ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : '对比'}
              </button>
            </div>

            {/* 对比结果 */}
            {comparison && (
              <div className="mt-5 pt-4 border-t border-gray-200 dark:border-gray-700">
                <div className="text-xs text-gray-500 dark:text-gray-400 mb-2">对比结果</div>
                <div className="text-3xl font-bold text-gray-900 dark:text-white mb-1">
                  {comparison.percentile_rank !== null ? `p${comparison.percentile_rank}` : 'N/A'}
                </div>
                <div className={`text-sm font-medium ${VERDICT_LABELS[comparison.verdict]?.color || ''}`}>
                  {VERDICT_LABELS[comparison.verdict]?.label || comparison.verdict}
                </div>
                <div className="text-xs text-gray-500 dark:text-gray-400 mt-2">
                  样本量:{comparison.sample_size}
                </div>
              </div>
            )}
          </div>

          {/* 对比图表 */}
          <div className="lg:col-span-2 bg-white dark:bg-gray-800 rounded-xl p-5 shadow-sm border border-gray-100 dark:border-gray-700">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">分位数对比</h2>
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height={320}>
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#374151" opacity={0.3} />
                  <XAxis dataKey="name" stroke="#6b7280" fontSize={12} />
                  <YAxis stroke="#6b7280" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#1f2937',
                      border: '1px solid #374151',
                      borderRadius: '8px',
                      color: '#f9fafb',
                    }}
                  />
                  <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                    {chartData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-80 flex items-center justify-center text-gray-400 dark:text-gray-500">
                <div className="text-center">
                  <BarChart3 className="w-12 h-12 mx-auto mb-3 opacity-40" />
                  <p>选择参数并点击"对比"查看结果</p>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Benchmark 列表 */}
        <div className="mt-6 bg-white dark:bg-gray-800 rounded-xl p-5 shadow-sm border border-gray-100 dark:border-gray-700">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">所有基准线</h2>
            <button
              onClick={loadInitial}
              className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 dark:hover:text-gray-300"
            >
              <RefreshCw className="w-4 h-4" /> 刷新
            </button>
          </div>
          {loading ? (
            <div className="flex justify-center py-12">
              <Loader2 className="w-6 h-6 text-emerald-500 animate-spin" />
            </div>
          ) : benchmarks.length === 0 ? (
            <div className="text-center py-12 text-gray-500 dark:text-gray-400">
              <Database className="w-10 h-10 mx-auto mb-2 opacity-40" />
              <p className="text-sm">暂无基准数据,点击右上角"手动聚合"生成</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700">
                    <th className="py-2 px-3">类目</th>
                    <th className="py-2 px-3">地域</th>
                    <th className="py-2 px-3">时段</th>
                    <th className="py-2 px-3">指标</th>
                    <th className="py-2 px-3 text-right">p25</th>
                    <th className="py-2 px-3 text-right">p50</th>
                    <th className="py-2 px-3 text-right">p75</th>
                    <th className="py-2 px-3 text-right">p90</th>
                    <th className="py-2 px-3 text-right">样本</th>
                  </tr>
                </thead>
                <tbody>
                  {benchmarks.map((b) => (
                    <tr key={b.id} className="border-b border-gray-100 dark:border-gray-700/50">
                      <td className="py-2 px-3 text-gray-900 dark:text-white">{b.category_l3}</td>
                      <td className="py-2 px-3 text-gray-600 dark:text-gray-300">{b.region}</td>
                      <td className="py-2 px-3 text-gray-600 dark:text-gray-300">{b.time_bucket}</td>
                      <td className="py-2 px-3 font-mono text-indigo-600 dark:text-indigo-400">{b.metric_name}</td>
                      <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">{b.p25?.toFixed(3) ?? '-'}</td>
                      <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">{b.p50?.toFixed(3) ?? '-'}</td>
                      <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">{b.p75?.toFixed(3) ?? '-'}</td>
                      <td className="py-2 px-3 text-right text-gray-600 dark:text-gray-300">{b.p90?.toFixed(3) ?? '-'}</td>
                      <td className="py-2 px-3 text-right text-gray-500 dark:text-gray-400">{b.sample_size}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </motion.div>
    </div>
  );
}

function StatCard({ label, value, icon, color }: {
  label: string;
  value: number;
  icon: React.ReactNode;
  color: 'indigo' | 'emerald' | 'purple' | 'amber';
}) {
  const colorMap = {
    indigo: 'text-indigo-600 dark:text-indigo-400 bg-indigo-50 dark:bg-indigo-900/20',
    emerald: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-900/20',
    purple: 'text-purple-600 dark:text-purple-400 bg-purple-50 dark:bg-purple-900/20',
    amber: 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/20',
  };
  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-100 dark:border-gray-700">
      <div className={`inline-flex p-2 rounded-lg mb-2 ${colorMap[color]}`}>{icon}</div>
      <div className="text-2xl font-bold text-gray-900 dark:text-white">
        {value.toLocaleString()}
      </div>
      <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">{label}</div>
    </div>
  );
}
