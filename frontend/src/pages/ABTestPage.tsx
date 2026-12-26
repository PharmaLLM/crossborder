import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { FlaskConical, Play, BarChart3, Trophy, Plus, Pause } from 'lucide-react';
import { useAppStore } from '../store';
import { abTestAPI } from '../services/api';
import StatCard from '../components/StatCard';
import type { ABTestExperiment } from '../types';

export default function ABTestPage() {
  const { addToast } = useAppStore();
  const [experiments, setExperiments] = useState<ABTestExperiment[]>([]);
  const [selectedExp, setSelectedExp] = useState<number | null>(null);
  const [results, setResults] = useState<any>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [showVariant, setShowVariant] = useState<number | null>(null);
  const [newExp, setNewExp] = useState({ name: '', test_type: 'listing_title', description: '' });
  const [newVariant, setNewVariant] = useState({ variant_name: '', content: '', variant_type: 'control' });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    abTestAPI.list()
      .then((res) => {
        const list = Array.isArray(res) ? res : res.experiments || res.data || [];
        setExperiments(list);
      })
      .catch(() => setExperiments([]))
      .finally(() => setLoading(false));
  }, []);

  const totalExperiments = experiments.length;
  const runningExperiments = experiments.filter(e => e.status === 'running').length;
  const completedExperiments = experiments.filter(e => e.status === 'completed').length;
  const winnerExperiments = experiments.filter(e => e.winner).length;

  const handleCreate = () => {
    if (!newExp.name.trim()) return;
    abTestAPI.create({ name: newExp.name, test_type: newExp.test_type, description: newExp.description })
      .then((exp) => {
        setNewExp({ name: '', test_type: 'listing_title', description: '' });
        setShowCreate(false);
        setShowVariant(exp.id);
        abTestAPI.list().then((res) => { setExperiments(Array.isArray(res) ? res : res.experiments || res.data || []); });
        addToast({ type: 'action', title: '实验已创建', message: `${exp.name} 已创建，请添加变体` });
      })
      .catch(() => {
        setShowCreate(false);
        addToast({ type: 'alert', title: '创建失败', message: '实验创建失败，请重试' });
      });
  };

  const handleAddVariant = (expId: number) => {
    if (!newVariant.variant_name.trim() || !newVariant.content.trim()) return;
    abTestAPI.addVariant(expId, { variant_name: newVariant.variant_name, content: newVariant.content, variant_type: newVariant.variant_type })
      .then(() => {
        setNewVariant({ variant_name: '', content: '', variant_type: 'control' });
        abTestAPI.list().then((res) => { setExperiments(Array.isArray(res) ? res : res.experiments || res.data || []); });
        addToast({ type: 'action', title: '变体已添加', message: `${newVariant.variant_name} 已添加到实验` });
      })
      .catch(() => {
        addToast({ type: 'alert', title: '添加失败', message: '变体添加失败，请重试' });
      });
  };

  const handleStart = (expId: number) => {
    abTestAPI.start(expId)
      .then(() => {
        abTestAPI.list().then((res) => { setExperiments(Array.isArray(res) ? res : res.experiments || res.data || []); });
        addToast({ type: 'action', title: '实验已启动', message: '实验开始运行' });
      })
      .catch(() => {
        addToast({ type: 'alert', title: '启动失败', message: '实验启动失败，请确保已添加变体' });
      });
  };

  const handleSelectExp = (expId: number) => {
    if (selectedExp === expId) {
      setSelectedExp(null);
      setResults(null);
      return;
    }
    setSelectedExp(expId);
    setResults(null);
    abTestAPI.getResults(expId)
      .then(setResults)
      .catch(() => setResults(null));
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'running': return 'bg-success-500/15 text-success-500';
      case 'completed': return 'bg-info-500/15 text-info-400';
      case 'draft': return 'bg-neutral-500/15 text-neutral-400';
      case 'paused': return 'bg-warning-500/15 text-warning-400';
      default: return 'bg-neutral-500/15 text-neutral-400';
    }
  };

  const getStatusLabel = (status: string) => {
    switch (status) {
      case 'running': return '运行中';
      case 'completed': return '已完成';
      case 'draft': return '草稿';
      case 'paused': return '已暂停';
      default: return status;
    }
  };

  const getTestTypeLabel = (type: string) => {
    switch (type) {
      case 'listing_title': return 'Listing标题';
      case 'ad_copy': return '广告文案';
      case 'hook': return '钩子文案';
      case 'product_image': return '产品图片';
      case 'pricing': return '定价策略';
      default: return type;
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="text-neutral-500 animate-pulse">加载中...</div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="实验总数" value={totalExperiments} icon={FlaskConical} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="运行中" value={runningExperiments} icon={Play} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="已完成" value={completedExperiments} icon={BarChart3} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="胜出实验" value={winnerExperiments} icon={Trophy} color="text-warning-400" bgColor="bg-warning-500/15" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <FlaskConical size={16} className="text-brand-400" />
                实验列表
              </h3>
              <button onClick={() => setShowCreate(!showCreate)} className="flex items-center gap-1 px-3 py-1.5 bg-brand-500/15 text-brand-400 text-xs font-medium rounded-lg hover:bg-brand-500/20 transition-colors">
                <Plus size={14} /> 创建实验
              </button>
            </div>

            {showCreate && (
              <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="p-4 border-b border-neutral-800 bg-neutral-800/50 space-y-2">
                <input type="text" value={newExp.name} onChange={(e) => setNewExp({ ...newExp, name: e.target.value })} placeholder="实验名称" className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                <div className="grid grid-cols-2 gap-2">
                  <select value={newExp.test_type} onChange={(e) => setNewExp({ ...newExp, test_type: e.target.value })} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
                    <option value="listing_title">Listing标题</option>
                    <option value="ad_copy">广告文案</option>
                    <option value="hook">钩子文案</option>
                    <option value="product_image">产品图片</option>
                    <option value="pricing">定价策略</option>
                  </select>
                  <input type="text" value={newExp.description} onChange={(e) => setNewExp({ ...newExp, description: e.target.value })} placeholder="实验描述" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                </div>
                <div className="flex justify-end gap-2">
                  <button onClick={() => setShowCreate(false)} className="px-4 py-2 text-sm text-neutral-300 hover:text-neutral-200 transition-colors">取消</button>
                  <button onClick={handleCreate} className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">创建</button>
                </div>
              </motion.div>
            )}

            {experiments.length === 0 ? (
              <div className="p-8 text-center">
                <FlaskConical size={32} className="mx-auto text-neutral-600 mb-2" />
                <p className="text-sm text-neutral-500">暂无实验</p>
                <p className="text-xs text-neutral-600 mt-1">创建第一个A/B测试实验</p>
              </div>
            ) : (
              <div className="divide-y divide-neutral-800">
                {experiments.map((exp) => (
                  <div key={exp.id}>
                    <button
                      onClick={() => handleSelectExp(exp.id)}
                      className={`w-full text-left p-4 hover:bg-neutral-800 transition-colors ${selectedExp === exp.id ? 'bg-brand-500/5' : ''}`}
                    >
                      <div className="flex items-center justify-between">
                        <div>
                          <p className="text-sm font-medium text-neutral-100">{exp.name}</p>
                          <p className="text-xs text-neutral-400">{getTestTypeLabel(exp.test_type)} · {exp.variants?.length || 0} 个变体</p>
                        </div>
                        <div className="flex items-center gap-3">
                          {exp.winner && (
                            <span className="text-xs text-warning-400 flex items-center gap-1">
                              <Trophy size={12} /> {exp.winner}
                            </span>
                          )}
                          <span className={`px-2 py-0.5 text-xs font-medium rounded-full ${getStatusColor(exp.status)}`}>
                            {getStatusLabel(exp.status)}
                          </span>
                          {exp.status === 'draft' && (
                            <button
                              onClick={(e) => { e.stopPropagation(); handleStart(exp.id); }}
                              className="p-1.5 bg-success-500/15 text-success-500 rounded-lg hover:bg-success-500/20 transition-colors"
                            >
                              <Play size={14} />
                            </button>
                          )}
                          {exp.status === 'running' && (
                            <span className="p-1.5 bg-warning-500/15 text-warning-400 rounded-lg">
                              <Pause size={14} />
                            </span>
                          )}
                        </div>
                      </div>
                    </button>

                    {selectedExp === exp.id && (
                      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="p-4 bg-neutral-800/30 border-t border-neutral-800">
                        <div className="flex items-center justify-between mb-3">
                          <h4 className="text-xs font-semibold text-neutral-300">变体列表</h4>
                          <button
                            onClick={() => setShowVariant(showVariant === exp.id ? null : exp.id)}
                            className="flex items-center gap-1 px-2 py-1 bg-brand-500/15 text-brand-400 text-xs font-medium rounded-lg hover:bg-brand-500/20 transition-colors"
                          >
                            <Plus size={12} /> 添加变体
                          </button>
                        </div>

                        {showVariant === exp.id && (
                          <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="mb-3 p-3 bg-neutral-800/50 rounded-lg space-y-2">
                            <div className="grid grid-cols-2 gap-2">
                              <input type="text" value={newVariant.variant_name} onChange={(e) => setNewVariant({ ...newVariant, variant_name: e.target.value })} placeholder="变体名称" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                              <select value={newVariant.variant_type} onChange={(e) => setNewVariant({ ...newVariant, variant_type: e.target.value })} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
                                <option value="control">对照组</option>
                                <option value="treatment">实验组</option>
                              </select>
                            </div>
                            <textarea value={newVariant.content} onChange={(e) => setNewVariant({ ...newVariant, content: e.target.value })} placeholder="变体内容" rows={2} className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 resize-none" />
                            <div className="flex justify-end gap-2">
                              <button onClick={() => setShowVariant(null)} className="px-3 py-1.5 text-sm text-neutral-300 hover:text-neutral-200 transition-colors">取消</button>
                              <button onClick={() => handleAddVariant(exp.id)} className="px-3 py-1.5 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">添加</button>
                            </div>
                          </motion.div>
                        )}

                        {exp.variants && exp.variants.length > 0 ? (
                          <div className="overflow-x-auto">
                            <table className="w-full text-xs">
                              <thead>
                                <tr className="text-neutral-400 border-b border-neutral-700">
                                  <th className="text-left py-2 px-2">变体</th>
                                  <th className="text-right py-2 px-2">展示次数</th>
                                  <th className="text-right py-2 px-2">转化次数</th>
                                  <th className="text-right py-2 px-2">转化率</th>
                                </tr>
                              </thead>
                              <tbody>
                                {exp.variants.map((v, i) => (
                                  <tr key={i} className="border-b border-neutral-800">
                                    <td className="py-2 px-2 text-neutral-200">{v.variant_name}</td>
                                    <td className="py-2 px-2 text-right text-neutral-300">{v.impressions}</td>
                                    <td className="py-2 px-2 text-right text-neutral-300">{v.conversions}</td>
                                    <td className="py-2 px-2 text-right text-neutral-200 font-medium">{(v.conversion_rate * 100).toFixed(2)}%</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        ) : (
                          <p className="text-xs text-neutral-500 text-center py-2">暂无变体数据</p>
                        )}

                        {results && (
                          <div className="mt-3 p-3 bg-neutral-800/50 rounded-lg space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="text-xs text-neutral-400">置信度</span>
                              <span className="text-xs text-neutral-200 font-medium">{results.confidence ? `${(results.confidence * 100).toFixed(1)}%` : '计算中...'}</span>
                            </div>
                            {results.winner && (
                              <div className="flex items-center justify-between">
                                <span className="text-xs text-neutral-400">胜出变体</span>
                                <span className="text-xs text-warning-400 font-medium flex items-center gap-1">
                                  <Trophy size={12} /> {results.winner}
                                </span>
                              </div>
                            )}
                          </div>
                        )}
                      </motion.div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <BarChart3 size={16} className="text-info-400" />
                实验概览
              </h3>
            </div>
            <div className="p-4 space-y-3">
              <div className="p-3 bg-success-500/5 border border-success-500/20 rounded-lg">
                <p className="text-xs font-medium text-success-700">运行中实验</p>
                <p className="text-xs text-neutral-400 mt-1">当前有 {runningExperiments} 个实验正在运行</p>
              </div>
              <div className="p-3 bg-info-500/5 border border-info-500/20 rounded-lg">
                <p className="text-xs font-medium text-info-700">已完成实验</p>
                <p className="text-xs text-neutral-400 mt-1">共 {completedExperiments} 个实验已产出结果</p>
              </div>
              <div className="p-3 bg-warning-500/5 border border-warning-500/20 rounded-lg">
                <p className="text-xs font-medium text-warning-700">胜出率</p>
                <p className="text-xs text-neutral-400 mt-1">{completedExperiments > 0 ? `${((winnerExperiments / completedExperiments) * 100).toFixed(0)}%` : '0%'} 的已完成实验有明确胜出者</p>
              </div>
            </div>
          </div>

          <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <Trophy size={16} className="text-warning-400" />
                最佳实践
              </h3>
            </div>
            <div className="p-4 space-y-3">
              <div className="p-3 bg-neutral-800/50 rounded-lg">
                <p className="text-xs font-medium text-neutral-300">确保样本量充足</p>
                <p className="text-xs text-neutral-500 mt-1">每个变体至少需要1000次展示才能得出统计显著结论</p>
              </div>
              <div className="p-3 bg-neutral-800/50 rounded-lg">
                <p className="text-xs font-medium text-neutral-300">一次只测试一个变量</p>
                <p className="text-xs text-neutral-500 mt-1">避免同时修改多个元素，确保结果可归因</p>
              </div>
              <div className="p-3 bg-neutral-800/50 rounded-lg">
                <p className="text-xs font-medium text-neutral-300">运行时间足够长</p>
                <p className="text-xs text-neutral-500 mt-1">建议至少运行7天以覆盖不同时段的用户行为</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
