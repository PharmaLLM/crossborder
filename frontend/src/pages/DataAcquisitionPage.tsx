import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import {
  Globe, Play, Clock, TrendingDown, TrendingUp,
  Plus, Trash2, RefreshCw, ChevronRight,
  ArrowUpRight, ArrowDownRight, Activity, FileText, DollarSign,
} from 'lucide-react';
import { useAppStore } from '../store';
import { scraperAPI, platformAPI } from '../services/api';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import EmptyState from '../components/EmptyState';

interface ScrapeHistoryItem {
  id: number;
  source: string;
  data_type: string;
  record_count: number;
  status: string;
  details: string;
  created_at: string;
}

interface ScheduledTask {
  id: string;
  name: string;
  urls: string[];
  data_type: string;
  interval_seconds: number;
  platform: string;
  active: number | boolean;
  last_run: string | null;
  created_at: string;
}

interface PriceChange {
  product_id: string;
  competitor_name: string;
  platform: string;
  old_price: number;
  new_price: number;
  change_percent: number;
  direction: string;
  analysis_date: string;
}

interface PlatformItem {
  id: string;
  name: string;
  connected: boolean;
}

export default function DataAcquisitionPage() {
  const { activeTabs, setActiveTab, addToast } = useAppStore();
  const activeTab = activeTabs['data-acquisition'] || 'sources';

  const [platforms, setPlatforms] = useState<PlatformItem[]>([]);
  const [history, setHistory] = useState<ScrapeHistoryItem[]>([]);
  const [tasks, setTasks] = useState<ScheduledTask[]>([]);
  const [priceChanges, setPriceChanges] = useState<PriceChange[]>([]);
  const [_loading, setLoading] = useState(false);

  const [showNewScrape, setShowNewScrape] = useState(false);
  const [newScrape, setNewScrape] = useState({ url: '', data_type: 'products', platform: 'amazon' });

  const [showNewSchedule, setShowNewSchedule] = useState(false);
  const [newSchedule, setNewSchedule] = useState({
    name: '', urls: '', data_type: 'products', interval_seconds: 3600, platform: 'amazon',
  });

  const tabs = [
    { id: 'sources', label: '数据源管理', icon: Globe },
    { id: 'tasks', label: '抓取任务', icon: Play },
    { id: 'schedule', label: '定时调度', icon: Clock },
    { id: 'prices', label: '价格变动', icon: DollarSign },
  ];

  useEffect(() => {
    loadData();
  }, []);

  const loadData = () => {
    setLoading(true);
    Promise.all([
      platformAPI.list().catch(() => []),
      scraperAPI.getHistory().then((r) => r.data || r).catch(() => []),
      scraperAPI.listSchedules().then((r) => r.data || r).catch(() => []),
      scraperAPI.getPriceChanges().then((r) => r.data || r).catch(() => []),
    ]).then(([plats, hist, sch, pc]) => {
      setPlatforms((Array.isArray(plats) ? plats : plats.data || []).map((p: { platform?: string; id?: string; name?: string; connected?: boolean }) => ({ ...p, id: p.id || p.platform || '', name: p.name || p.platform || '', connected: p.connected === true })));
      setHistory(Array.isArray(hist) ? hist : []);
      setTasks(Array.isArray(sch) ? sch : []);
      setPriceChanges(Array.isArray(pc) ? pc : []);
      setLoading(false);
    });
  };

  const handleNewScrape = () => {
    if (!newScrape.url.trim()) return;
    scraperAPI.scrape(newScrape.url, newScrape.data_type, newScrape.platform)
      .then(() => {
        setShowNewScrape(false);
        setNewScrape({ url: '', data_type: 'products', platform: 'amazon' });
        addToast({ type: 'action', title: '抓取已启动', message: `${newScrape.url} 抓取任务已提交` });
        setTimeout(() => scraperAPI.getHistory().then((r) => setHistory(Array.isArray(r.data || r) ? r.data || r : [])), 2000);
      })
      .catch(() => {
        addToast({ type: 'reminder', title: '抓取失败', message: '请检查URL和网络连接' });
        setShowNewScrape(false);
      });
  };

  const handleCreateSchedule = () => {
    if (!newSchedule.name.trim() || !newSchedule.urls.trim()) return;
    const urls = newSchedule.urls.split('\n').map((u) => u.trim()).filter(Boolean);
    scraperAPI.createSchedule({
      name: newSchedule.name,
      urls,
      data_type: newSchedule.data_type,
      interval_seconds: newSchedule.interval_seconds,
      platform: newSchedule.platform,
    }).then(() => {
      setShowNewSchedule(false);
      setNewSchedule({ name: '', urls: '', data_type: 'products', interval_seconds: 3600, platform: 'amazon' });
      addToast({ type: 'action', title: '调度已创建', message: `${newSchedule.name} 已创建` });
      scraperAPI.listSchedules().then((r) => setTasks(Array.isArray(r.data || r) ? r.data || r : []));
    }).catch(() => setShowNewSchedule(false));
  };

  const handleToggleTask = (taskId: string) => {
    scraperAPI.toggleSchedule(taskId).then(() => {
      scraperAPI.listSchedules().then((r) => setTasks(Array.isArray(r.data || r) ? r.data || r : []));
    });
  };

  const handleDeleteTask = (taskId: string) => {
    scraperAPI.deleteSchedule(taskId).then(() => {
      addToast({ type: 'action', title: '已删除', message: '调度任务已删除' });
      scraperAPI.listSchedules().then((r) => setTasks(Array.isArray(r.data || r) ? r.data || r : []));
    });
  };

  const successCount = history.filter((h) => h.status === 'success').length;
  const failedCount = history.filter((h) => h.status === 'failed').length;
  const activeTaskCount = tasks.filter((t) => t.active).length;

  const formatInterval = (seconds: number) => {
    if (seconds < 60) return `${seconds}秒`;
    if (seconds < 3600) return `${Math.round(seconds / 60)}分钟`;
    return `${Math.round(seconds / 3600)}小时`;
  };

  const dataTypeLabel: Record<string, string> = {
    products: '商品',
    reviews: '评论',
    prices: '价格',
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="数据源" value={platforms.length} icon={Globe} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="抓取成功" value={successCount} icon={Activity} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="抓取失败" value={failedCount} icon={FileText} color="text-danger-400" bgColor="bg-danger-500/10" />
        <StatCard title="活跃调度" value={activeTaskCount} icon={Clock} color="text-warning-400" bgColor="bg-warning-500/15" />
      </div>

      <div className="flex gap-1 p-1 bg-neutral-800/50 rounded-xl">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab('data-acquisition', tab.id)}
              className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                isActive
                  ? 'bg-brand-500/20 text-brand-400 shadow-sm'
                  : 'text-neutral-400 hover:text-neutral-200 hover:bg-neutral-700/50'
              }`}
            >
              <Icon size={16} />
              <span className="hidden sm:inline">{tab.label}</span>
            </button>
          );
        })}
      </div>

      {activeTab === 'sources' && (
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-neutral-100">已连接平台</h3>
          </div>

          {platforms.length === 0 ? (
            <EmptyState title="暂无数据源" description="连接电商平台以开始采集数据" />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {platforms.map((p) => (
                <div key={p.id} className="card-medical p-4 flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-brand-500/15 flex items-center justify-center">
                      <Globe size={20} className="text-brand-400" />
                    </div>
                    <div>
                      <p className="text-sm font-medium text-neutral-100">{p.name}</p>
                      <p className="text-xs text-neutral-500">{p.id}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={p.connected ? 'active' : 'pending'} />
                    <button
                      onClick={() => {
                        platformAPI.sync(p.id).then((result) => {
                          if (!result.success) throw new Error(result.error || '同步未完成');
                          addToast({ type: 'action', title: '同步完成', message: result.data?.scope || `${p.name} 数据已保存` });
                        }).catch((err) => addToast({ type: 'alert', title: '同步未完成', message: err.message || '请检查平台连接' }));
                      }}
                      className="p-1.5 rounded-lg hover:bg-neutral-700/50 text-neutral-400 hover:text-neutral-200 transition-colors"
                      title="同步"
                    >
                      <RefreshCw size={14} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="flex items-center justify-between mt-6">
            <h3 className="text-lg font-semibold text-neutral-100">快速操作</h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <button
              onClick={() => setShowNewScrape(true)}
              className="card-medical p-4 flex items-center gap-3 hover:border-brand-500/30 transition-colors text-left"
            >
              <div className="p-2 rounded-lg bg-brand-500/15">
                <Play size={18} className="text-brand-400" />
              </div>
              <div>
                <p className="text-sm font-medium text-neutral-100">立即抓取</p>
                <p className="text-xs text-neutral-500">输入URL开始数据采集</p>
              </div>
              <ChevronRight size={16} className="text-neutral-600 ml-auto" />
            </button>

            <button
              onClick={() => {
                setActiveTab('data-acquisition', 'schedule');
              }}
              className="card-medical p-4 flex items-center gap-3 hover:border-brand-500/30 transition-colors text-left"
            >
              <div className="p-2 rounded-lg bg-warning-500/15">
                <Clock size={18} className="text-warning-400" />
              </div>
              <div>
                <p className="text-sm font-medium text-neutral-100">创建调度</p>
                <p className="text-xs text-neutral-500">设置定时自动采集</p>
              </div>
              <ChevronRight size={16} className="text-neutral-600 ml-auto" />
            </button>

            <button
              onClick={() => {
                setActiveTab('data-acquisition', 'prices');
              }}
              className="card-medical p-4 flex items-center gap-3 hover:border-brand-500/30 transition-colors text-left"
            >
              <div className="p-2 rounded-lg bg-success-500/15">
                <DollarSign size={18} className="text-success-500" />
              </div>
              <div>
                <p className="text-sm font-medium text-neutral-100">价格变动</p>
                <p className="text-xs text-neutral-500">查看竞品价格变化</p>
              </div>
              <ChevronRight size={16} className="text-neutral-600 ml-auto" />
            </button>
          </div>
        </motion.div>
      )}

      {activeTab === 'tasks' && (
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-neutral-100">抓取记录</h3>
            <button
              onClick={() => setShowNewScrape(true)}
              className="btn-primary flex items-center gap-1.5 text-sm"
            >
              <Plus size={14} />
              新建抓取
            </button>
          </div>

          {history.length === 0 ? (
            <EmptyState title="暂无抓取记录" description="开始第一次数据采集" />
          ) : (
            <div className="card-medical overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-neutral-800">
                      <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">来源</th>
                      <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">类型</th>
                      <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">记录数</th>
                      <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">状态</th>
                      <th className="text-left px-4 py-3 text-xs font-medium text-neutral-400 uppercase">时间</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-800/50">
                    {history.map((h) => (
                      <tr key={h.id} className="hover:bg-neutral-800/30 transition-colors">
                        <td className="px-4 py-3 text-neutral-200">{h.source}</td>
                        <td className="px-4 py-3">
                          <span className="text-neutral-300">{dataTypeLabel[h.data_type] || h.data_type}</span>
                        </td>
                        <td className="px-4 py-3 text-neutral-300">{h.record_count}</td>
                        <td className="px-4 py-3">
                          <StatusBadge
                            status={
                              h.status === 'success' ? 'completed' :
                              h.status === 'failed' ? 'negative' :
                              'in_progress'
                            }
                          />
                        </td>
                        <td className="px-4 py-3 text-neutral-500 text-xs">
                          {h.created_at ? new Date(h.created_at + 'Z').toLocaleString('zh-CN') : '-'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </motion.div>
      )}

      {activeTab === 'schedule' && (
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-neutral-100">定时调度任务</h3>
            <button
              onClick={() => setShowNewSchedule(true)}
              className="btn-primary flex items-center gap-1.5 text-sm"
            >
              <Plus size={14} />
              创建调度
            </button>
          </div>

          {tasks.length === 0 ? (
            <EmptyState title="暂无调度任务" description="创建定时任务自动采集数据" />
          ) : (
            <div className="space-y-3">
              {tasks.map((task) => (
                <div key={task.id} className="card-medical p-4">
                  <div className="flex items-start justify-between">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <h4 className="text-sm font-medium text-neutral-100 truncate">{task.name}</h4>
                        <StatusBadge status={task.active ? 'active' : 'paused'} />
                      </div>
                      <div className="mt-2 space-y-1">
                        <div className="flex items-center gap-4 text-xs text-neutral-500">
                          <span className="flex items-center gap-1">
                            <Globe size={12} />
                            {task.platform}
                          </span>
                          <span className="flex items-center gap-1">
                            <FileText size={12} />
                            {dataTypeLabel[task.data_type] || task.data_type}
                          </span>
                          <span className="flex items-center gap-1">
                            <Clock size={12} />
                            {formatInterval(task.interval_seconds)}
                          </span>
                        </div>
                        <div className="text-xs text-neutral-600 truncate">
                          {Array.isArray(task.urls) ? task.urls.join(', ') : task.urls}
                        </div>
                        {task.last_run && (
                          <div className="text-xs text-neutral-600">
                            上次运行: {new Date(task.last_run + 'Z').toLocaleString('zh-CN')}
                          </div>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 ml-4">
                      <button
                        onClick={() => handleToggleTask(task.id)}
                        className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                          task.active ? 'bg-brand-500' : 'bg-neutral-700'
                        }`}
                      >
                        <span
                          className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                            task.active ? 'translate-x-6' : 'translate-x-1'
                          }`}
                        />
                      </button>
                      <button
                        onClick={() => handleDeleteTask(task.id)}
                        className="p-1.5 rounded-lg hover:bg-danger-500/10 text-neutral-500 hover:text-danger-400 transition-colors"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </motion.div>
      )}

      {activeTab === 'prices' && (
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-neutral-100">价格变动追踪</h3>
            <button
              onClick={() => {
                scraperAPI.getPriceChanges().then((r) => {
                  setPriceChanges(Array.isArray(r.data || r) ? r.data || r : []);
                });
              }}
              className="btn-secondary flex items-center gap-1.5 text-sm"
            >
              <RefreshCw size={14} />
              刷新
            </button>
          </div>

          {priceChanges.length === 0 ? (
            <EmptyState title="暂无价格变动" description="采集竞品价格后自动检测变化" />
          ) : (
            <div className="space-y-2">
              {priceChanges.map((pc, idx) => (
                <div
                  key={`${pc.product_id}-${idx}`}
                  className={`card-medical p-4 flex items-center justify-between ${
                    pc.direction === 'down' ? 'border-l-2 border-l-success-500' : 'border-l-2 border-l-danger-500'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-lg ${
                      pc.direction === 'down' ? 'bg-success-500/15' : 'bg-danger-500/15'
                    }`}>
                      {pc.direction === 'down' ? (
                        <TrendingDown size={18} className="text-success-400" />
                      ) : (
                        <TrendingUp size={18} className="text-danger-400" />
                      )}
                    </div>
                    <div>
                      <p className="text-sm font-medium text-neutral-100">
                        {pc.competitor_name || pc.product_id}
                      </p>
                      <p className="text-xs text-neutral-500">
                        {pc.platform} · {pc.product_id}
                      </p>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="flex items-center gap-2 text-sm">
                      <span className="text-neutral-500">${pc.old_price?.toFixed(2)}</span>
                      <ArrowUpRight size={14} className="text-neutral-600" />
                      <span className={`font-medium ${
                        pc.direction === 'down' ? 'text-success-400' : 'text-danger-400'
                      }`}>
                        ${pc.new_price?.toFixed(2)}
                      </span>
                    </div>
                    <p className={`text-xs mt-0.5 ${
                      pc.direction === 'down' ? 'text-success-500' : 'text-danger-400'
                    }`}>
                      {pc.direction === 'down' ? (
                        <span className="flex items-center gap-0.5 justify-end">
                          <ArrowDownRight size={12} />
                          {Math.abs(pc.change_percent)}% {pc.direction === 'down' ? '降价机会' : '涨价'}
                        </span>
                      ) : (
                        <span className="flex items-center gap-0.5 justify-end">
                          <ArrowUpRight size={12} />
                          {Math.abs(pc.change_percent)}% 涨价
                        </span>
                      )}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </motion.div>
      )}

      {showNewScrape && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" onClick={() => setShowNewScrape(false)}>
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="bg-neutral-800 border border-neutral-700 rounded-xl p-6 w-full max-w-md mx-4"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-lg font-semibold text-neutral-100 mb-4">新建抓取</h3>
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-neutral-400 mb-1">URL</label>
                <input
                  type="text"
                  value={newScrape.url}
                  onChange={(e) => setNewScrape({ ...newScrape, url: e.target.value })}
                  placeholder="https://www.amazon.com/dp/..."
                  className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500"
                />
              </div>
              <div>
                <label className="block text-sm text-neutral-400 mb-1">数据类型</label>
                <select
                  value={newScrape.data_type}
                  onChange={(e) => setNewScrape({ ...newScrape, data_type: e.target.value })}
                  className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500"
                >
                  <option value="products">商品</option>
                  <option value="reviews">评论</option>
                  <option value="prices">价格</option>
                </select>
              </div>
              <div>
                <label className="block text-sm text-neutral-400 mb-1">平台</label>
                <select
                  value={newScrape.platform}
                  onChange={(e) => setNewScrape({ ...newScrape, platform: e.target.value })}
                  className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500"
                >
                  <option value="amazon">Amazon</option>
                  <option value="shopee">Shopee</option>
                  <option value="tiktok">TikTok Shop</option>
                  <option value="aliexpress">AliExpress</option>
                </select>
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowNewScrape(false)} className="btn-secondary flex-1 text-sm">
                  取消
                </button>
                <button onClick={handleNewScrape} className="btn-primary flex-1 text-sm">
                  开始抓取
                </button>
              </div>
            </div>
          </motion.div>
        </div>
      )}

      {showNewSchedule && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" onClick={() => setShowNewSchedule(false)}>
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="bg-neutral-800 border border-neutral-700 rounded-xl p-6 w-full max-w-md mx-4"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-lg font-semibold text-neutral-100 mb-4">创建调度任务</h3>
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-neutral-400 mb-1">任务名称</label>
                <input
                  type="text"
                  value={newSchedule.name}
                  onChange={(e) => setNewSchedule({ ...newSchedule, name: e.target.value })}
                  placeholder="例: Amazon商品监控"
                  className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500"
                />
              </div>
              <div>
                <label className="block text-sm text-neutral-400 mb-1">URL列表 (每行一个)</label>
                <textarea
                  value={newSchedule.urls}
                  onChange={(e) => setNewSchedule({ ...newSchedule, urls: e.target.value })}
                  placeholder="https://www.amazon.com/dp/..."
                  rows={3}
                  className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500 resize-none"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-sm text-neutral-400 mb-1">数据类型</label>
                  <select
                    value={newSchedule.data_type}
                    onChange={(e) => setNewSchedule({ ...newSchedule, data_type: e.target.value })}
                    className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500"
                  >
                    <option value="products">商品</option>
                    <option value="reviews">评论</option>
                    <option value="prices">价格</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-neutral-400 mb-1">平台</label>
                  <select
                    value={newSchedule.platform}
                    onChange={(e) => setNewSchedule({ ...newSchedule, platform: e.target.value })}
                    className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500"
                  >
                    <option value="amazon">Amazon</option>
                    <option value="shopee">Shopee</option>
                    <option value="tiktok">TikTok Shop</option>
                    <option value="aliexpress">AliExpress</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-sm text-neutral-400 mb-1">间隔时间 (秒)</label>
                <input
                  type="number"
                  value={newSchedule.interval_seconds}
                  onChange={(e) => setNewSchedule({ ...newSchedule, interval_seconds: parseInt(e.target.value) || 3600 })}
                  min={60}
                  className="w-full px-3 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-200 text-sm focus:outline-none focus:border-brand-500"
                />
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowNewSchedule(false)} className="btn-secondary flex-1 text-sm">
                  取消
                </button>
                <button onClick={handleCreateSchedule} className="btn-primary flex-1 text-sm">
                  创建
                </button>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </div>
  );
}
