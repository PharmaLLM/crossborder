import { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Clock, Play, Pause, Plus, Trash2, Calendar,
  Timer, Zap, ChevronDown, ChevronRight, AlertCircle, CheckCircle,
} from 'lucide-react';
import { taskSchedulerAPI } from '../services/api';
import { useAppStore } from '../store';

interface ScheduledTask {
  id: string;
  name: string;
  task_type: 'cron' | 'interval' | 'once';
  handler_name: string;
  params?: Record<string, unknown>;
  trigger_config?: Record<string, unknown>;
  enabled: boolean;
  status: 'pending' | 'running' | 'completed' | 'failed';
  last_run?: string;
  next_run?: string;
  run_count: number;
  error_count: number;
  last_result?: string;
  last_error?: string;
}

interface SchedulerStatus {
  running: boolean;
  total_tasks: number;
  enabled_tasks: number;
}

interface TaskTemplate {
  id: string;
  name: string;
  description: string;
  task_type: 'cron' | 'interval' | 'once';
  handler_name: string;
  trigger_config: Record<string, unknown>;
  params?: Record<string, unknown>;
}

const HANDLER_OPTIONS = [
  'run_workflow',
  'check_inventory',
  'monitor_competitors',
  'generate_daily_report',
  'optimize_ads',
];

const typeBadge: Record<string, { label: string; color: string; icon: typeof Clock }> = {
  cron: { label: 'Cron', color: 'bg-indigo-500/20 text-indigo-400', icon: Calendar },
  interval: { label: 'Interval', color: 'bg-amber-500/20 text-amber-400', icon: Timer },
  once: { label: 'Once', color: 'bg-cyan-500/20 text-cyan-400', icon: Zap },
};

const statusBadge: Record<string, { label: string; color: string }> = {
  pending: { label: '待执行', color: 'bg-neutral-500/20 text-neutral-400' },
  running: { label: '运行中', color: 'bg-blue-500/20 text-blue-400' },
  completed: { label: '已完成', color: 'bg-green-500/20 text-green-400' },
  failed: { label: '失败', color: 'bg-red-500/20 text-red-400' },
};

function formatTime(iso?: string) {
  if (!iso) return '-';
  try {
    return new Date(iso).toLocaleString('zh-CN', {
      month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: '2-digit',
    });
  } catch {
    return iso;
  }
}

export default function SchedulerPage() {
  const addToast = useAppStore((s) => s.addToast);
  const [tasks, setTasks] = useState<ScheduledTask[]>([]);
  const [status, setStatus] = useState<SchedulerStatus | null>(null);
  const [templates, setTemplates] = useState<TaskTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);

  // Create form state
  const [formName, setFormName] = useState('');
  const [formType, setFormType] = useState<'cron' | 'interval' | 'once'>('cron');
  const [formHandler, setFormHandler] = useState(HANDLER_OPTIONS[0]);
  const [formCronExpr, setFormCronExpr] = useState('0 2 * * *');
  const [formIntervalH, setFormIntervalH] = useState('0');
  const [formIntervalM, setFormIntervalM] = useState('30');
  const [formIntervalS, setFormIntervalS] = useState('0');
  const [formOnceDelay, setFormOnceDelay] = useState('60');
  const [formParams, setFormParams] = useState('{}');
  const [creating, setCreating] = useState(false);

  const fetchData = useCallback(async () => {
    try {
      const [t, s, tpl] = await Promise.all([
        taskSchedulerAPI.listTasks().catch(() => []),
        taskSchedulerAPI.getStatus().catch(() => null),
        taskSchedulerAPI.getTemplates().catch(() => []),
      ]);
      setTasks(Array.isArray(t) ? t : t?.tasks ?? []);
      setStatus(s);
      setTemplates(Array.isArray(tpl) ? tpl : tpl?.templates ?? []);
    } catch {
      // silent
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 30000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const handleToggleScheduler = async () => {
    try {
      if (status?.running) {
        await taskSchedulerAPI.stop();
      } else {
        await taskSchedulerAPI.start();
      }
      fetchData();
    } catch {
      // silent
    }
  };

  const handleToggleTask = async (taskId: string) => {
    try {
      await taskSchedulerAPI.toggleTask(taskId);
      fetchData();
    } catch {
      // silent
    }
  };

  const handleDeleteTask = async (taskId: string) => {
    try {
      await taskSchedulerAPI.deleteTask(taskId);
      fetchData();
    } catch {
      // silent
    }
  };

  const resetForm = () => {
    setFormName('');
    setFormType('cron');
    setFormHandler(HANDLER_OPTIONS[0]);
    setFormCronExpr('0 2 * * *');
    setFormIntervalH('0');
    setFormIntervalM('30');
    setFormIntervalS('0');
    setFormOnceDelay('60');
    setFormParams('{}');
  };

  const handleCreate = async () => {
    if (!formName.trim()) return;
    setCreating(true);
    try {
      let triggerConfig: Record<string, unknown> = {};
      if (formType === 'cron') {
        triggerConfig = { cron_expression: formCronExpr };
      } else if (formType === 'interval') {
        triggerConfig = {
          hours: parseInt(formIntervalH) || 0,
          minutes: parseInt(formIntervalM) || 0,
          seconds: parseInt(formIntervalS) || 0,
        };
      } else {
        triggerConfig = { delay_seconds: parseInt(formOnceDelay) || 60 };
      }

      let params = {};
      try {
        params = JSON.parse(formParams);
      } catch {
        params = {};
      }

      await taskSchedulerAPI.createTask({
        name: formName.trim(),
        task_type: formType,
        handler_name: formHandler,
        trigger_config: triggerConfig,
        params,
        enabled: true,
      });
      setShowCreateModal(false);
      resetForm();
      fetchData();
    } catch {
      // silent
    } finally {
      setCreating(false);
    }
  };

  const handleTemplateClick = async (tpl: TaskTemplate) => {
    setCreating(true);
    try {
      await taskSchedulerAPI.createTask({
        name: tpl.name,
        task_type: tpl.task_type,
        handler_name: tpl.handler_name,
        trigger_config: tpl.trigger_config,
        params: tpl.params,
        enabled: true,
      });
      addToast({ type: 'action', title: '模板已应用', message: `${tpl.name} 已创建` });
      fetchData();
    } catch {
      addToast({ type: 'alert', title: '模板应用失败', message: '请稍后重试' });
    } finally {
      setCreating(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-10 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse w-64" />
        <div className="h-16 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
        {[...Array(3)].map((_, i) => (
          <div key={i} className="h-14 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">任务调度</h1>
          <p className="text-sm text-neutral-400 mt-1">管理定时任务与自动化执行</p>
        </div>
        <button
          onClick={() => { resetForm(); setShowCreateModal(true); }}
          className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium rounded-lg transition-colors"
        >
          <Plus size={16} />
          新建任务
        </button>
      </div>

      {/* Status bar */}
      <div className="flex items-center gap-4 p-4 bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="flex items-center gap-2">
          <span
            className={`w-2.5 h-2.5 rounded-full ${
              status?.running ? 'bg-green-400 animate-pulse' : 'bg-neutral-500'
            }`}
          />
          <span className="text-sm text-neutral-300">
            {status?.running ? '调度器运行中' : '调度器已停止'}
          </span>
        </div>
        <button
          onClick={handleToggleScheduler}
          className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
            status?.running
              ? 'bg-red-500/15 text-red-400 hover:bg-red-500/25'
              : 'bg-green-500/15 text-green-400 hover:bg-green-500/25'
          }`}
        >
          {status?.running ? <Pause size={14} /> : <Play size={14} />}
          {status?.running ? '停止' : '启动'}
        </button>
        <div className="flex items-center gap-4 ml-auto text-xs text-neutral-400">
          <span>总任务 <span className="text-neutral-200 font-medium">{status?.total_tasks ?? tasks.length}</span></span>
          <span>已启用 <span className="text-indigo-400 font-medium">{status?.enabled_tasks ?? tasks.filter(t => t.enabled).length}</span></span>
        </div>
      </div>

      {/* Task list */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-neutral-800">
                <th className="w-8 py-3 px-2" />
                <th className="text-left py-3 px-3 text-neutral-400 font-medium">名称</th>
                <th className="text-left py-3 px-3 text-neutral-400 font-medium">类型</th>
                <th className="text-left py-3 px-3 text-neutral-400 font-medium">Handler</th>
                <th className="text-left py-3 px-3 text-neutral-400 font-medium">状态</th>
                <th className="text-left py-3 px-3 text-neutral-400 font-medium">上次运行</th>
                <th className="text-left py-3 px-3 text-neutral-400 font-medium">下次运行</th>
                <th className="text-center py-3 px-3 text-neutral-400 font-medium">运行次数</th>
                <th className="text-center py-3 px-3 text-neutral-400 font-medium">错误次数</th>
                <th className="text-center py-3 px-3 text-neutral-400 font-medium">操作</th>
              </tr>
            </thead>
            <tbody>
              {tasks.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-16 text-center">
                    <Clock size={32} className="mx-auto text-neutral-700 mb-3" />
                    <p className="text-neutral-500 text-sm">暂无调度任务</p>
                    <p className="text-neutral-600 text-xs mt-1">点击「新建任务」或使用下方模板快速创建</p>
                  </td>
                </tr>
              ) : (
                tasks.map((task) => {
                  const isExpanded = expandedId === task.id;
                  const tb = typeBadge[task.task_type] ?? typeBadge.cron;
                  const sb = statusBadge[task.status] ?? statusBadge.pending;
                  const TypeIcon = tb.icon;
                  return (
                    <motion.tr
                      key={task.id}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      className={`border-b border-neutral-800/50 ${!task.enabled ? 'opacity-50' : ''}`}
                    >
                      <td className="py-3 px-2">
                        <button
                          onClick={() => setExpandedId(isExpanded ? null : task.id)}
                          className="text-neutral-500 hover:text-neutral-300 transition-colors"
                        >
                          {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        </button>
                      </td>
                      <td className="py-3 px-3">
                        <span className="text-neutral-200 font-medium">{task.name}</span>
                      </td>
                      <td className="py-3 px-3">
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium ${tb.color}`}>
                          <TypeIcon size={10} />
                          {tb.label}
                        </span>
                      </td>
                      <td className="py-3 px-3">
                        <span className="text-neutral-400 font-mono">{task.handler_name}</span>
                      </td>
                      <td className="py-3 px-3">
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium ${sb.color}`}>
                          {task.status === 'completed' && <CheckCircle size={10} />}
                          {task.status === 'failed' && <AlertCircle size={10} />}
                          {sb.label}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-neutral-400">{formatTime(task.last_run)}</td>
                      <td className="py-3 px-3 text-neutral-400">{formatTime(task.next_run)}</td>
                      <td className="py-3 px-3 text-center text-neutral-300">{task.run_count ?? 0}</td>
                      <td className="py-3 px-3 text-center">
                        <span className={(task.error_count ?? 0) > 0 ? 'text-red-400' : 'text-neutral-500'}>
                          {task.error_count ?? 0}
                        </span>
                      </td>
                      <td className="py-3 px-3">
                        <div className="flex items-center justify-center gap-2">
                          <button
                            onClick={() => handleToggleTask(task.id)}
                            className={`relative w-9 h-5 rounded-full transition-colors ${
                              task.enabled ? 'bg-indigo-600' : 'bg-neutral-700'
                            }`}
                          >
                            <span
                              className={`absolute top-0.5 w-4 h-4 rounded-full bg-white transition-transform ${
                                task.enabled ? 'translate-x-4' : 'translate-x-0.5'
                              }`}
                            />
                          </button>
                          <button
                            onClick={() => handleDeleteTask(task.id)}
                            className="p-1 text-neutral-500 hover:text-red-400 transition-colors"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </motion.tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Expanded execution history */}
        <AnimatePresence>
          {expandedId && (() => {
            const task = tasks.find(t => t.id === expandedId);
            if (!task) return null;
            return (
              <motion.div
                key="expanded"
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                className="border-t border-neutral-800 overflow-hidden"
              >
                <div className="p-4 space-y-2">
                  <h4 className="text-xs font-semibold text-neutral-300 flex items-center gap-1.5">
                    <Clock size={12} className="text-indigo-400" />
                    执行历史
                  </h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="p-3 bg-neutral-800/50 rounded-lg border border-neutral-700/50">
                      <p className="text-[10px] text-neutral-500 mb-1">最近执行结果</p>
                      <p className="text-xs text-neutral-300 font-mono break-all">
                        {task.last_result ?? '无记录'}
                      </p>
                    </div>
                    <div className="p-3 bg-neutral-800/50 rounded-lg border border-neutral-700/50">
                      <p className="text-[10px] text-neutral-500 mb-1">最近错误信息</p>
                      <p className={`text-xs font-mono break-all ${task.last_error ? 'text-red-400' : 'text-neutral-500'}`}>
                        {task.last_error ?? '无错误'}
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-3 text-[10px] text-neutral-500">
                    <span>Trigger: <span className="text-neutral-400 font-mono">{JSON.stringify(task.trigger_config ?? {})}</span></span>
                    <span>Params: <span className="text-neutral-400 font-mono">{JSON.stringify(task.params ?? {})}</span></span>
                  </div>
                </div>
              </motion.div>
            );
          })()}
        </AnimatePresence>
      </div>

      {/* Quick templates */}
      {templates.length > 0 && (
        <div>
          <h2 className="text-sm font-semibold text-neutral-200 mb-3 flex items-center gap-2">
            <Zap size={14} className="text-amber-400" />
            快捷模板
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {templates.map((tpl) => {
              const tb = typeBadge[tpl.task_type] ?? typeBadge.cron;
              const TypeIcon = tb.icon;
              return (
                <motion.button
                  key={tpl.id}
                  onClick={() => handleTemplateClick(tpl)}
                  whileHover={{ scale: 1.02 }}
                  whileTap={{ scale: 0.98 }}
                  className="text-left p-4 bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 hover:border-indigo-500/40 transition-colors"
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-sm font-medium text-neutral-200">{tpl.name}</span>
                    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium ${tb.color}`}>
                      <TypeIcon size={10} />
                      {tb.label}
                    </span>
                  </div>
                  <p className="text-xs text-neutral-400 line-clamp-2">{tpl.description}</p>
                  <p className="text-[10px] text-neutral-600 mt-2 font-mono">{tpl.handler_name}</p>
                </motion.button>
              );
            })}
          </div>
        </div>
      )}

      {/* Create task modal */}
      <AnimatePresence>
        {showCreateModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm"
            onClick={() => setShowCreateModal(false)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.95, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 10 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-lg mx-4 bg-neutral-900 border border-neutral-800 rounded-2xl shadow-2xl overflow-hidden"
            >
              <div className="p-5 border-b border-neutral-800">
                <h3 className="text-base font-semibold text-neutral-100">新建任务</h3>
                <p className="text-xs text-neutral-500 mt-1">配置定时任务参数</p>
              </div>

              <div className="p-5 space-y-4 max-h-[70vh] overflow-y-auto">
                {/* Task name */}
                <div>
                  <label className="block text-xs text-neutral-400 mb-1.5">任务名称</label>
                  <input
                    type="text"
                    value={formName}
                    onChange={(e) => setFormName(e.target.value)}
                    placeholder="输入任务名称"
                    className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 placeholder:text-neutral-600 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40"
                  />
                </div>

                {/* Task type */}
                <div>
                  <label className="block text-xs text-neutral-400 mb-1.5">任务类型</label>
                  <div className="flex gap-2">
                    {(['cron', 'interval', 'once'] as const).map((t) => {
                      const tb = typeBadge[t];
                      const TypeIcon = tb.icon;
                      return (
                        <button
                          key={t}
                          onClick={() => setFormType(t)}
                          className={`flex-1 flex items-center justify-center gap-1.5 py-2 text-xs font-medium rounded-lg border transition-colors ${
                            formType === t
                              ? 'border-indigo-500 bg-indigo-500/15 text-indigo-400'
                              : 'border-neutral-700 bg-neutral-800 text-neutral-400 hover:border-neutral-600'
                          }`}
                        >
                          <TypeIcon size={12} />
                          {tb.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Handler */}
                <div>
                  <label className="block text-xs text-neutral-400 mb-1.5">Handler</label>
                  <select
                    value={formHandler}
                    onChange={(e) => setFormHandler(e.target.value)}
                    className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40"
                  >
                    {HANDLER_OPTIONS.map((h) => (
                      <option key={h} value={h}>{h}</option>
                    ))}
                  </select>
                </div>

                {/* Trigger config */}
                <div>
                  <label className="block text-xs text-neutral-400 mb-1.5">触发配置</label>
                  {formType === 'cron' && (
                    <input
                      type="text"
                      value={formCronExpr}
                      onChange={(e) => setFormCronExpr(e.target.value)}
                      placeholder="0 2 * * *"
                      className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 font-mono placeholder:text-neutral-600 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40"
                    />
                  )}
                  {formType === 'interval' && (
                    <div className="flex gap-2">
                      <div className="flex-1">
                        <input
                          type="number"
                          min="0"
                          value={formIntervalH}
                          onChange={(e) => setFormIntervalH(e.target.value)}
                          className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40"
                        />
                        <span className="text-[10px] text-neutral-500 mt-0.5 block">小时</span>
                      </div>
                      <div className="flex-1">
                        <input
                          type="number"
                          min="0"
                          value={formIntervalM}
                          onChange={(e) => setFormIntervalM(e.target.value)}
                          className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40"
                        />
                        <span className="text-[10px] text-neutral-500 mt-0.5 block">分钟</span>
                      </div>
                      <div className="flex-1">
                        <input
                          type="number"
                          min="0"
                          value={formIntervalS}
                          onChange={(e) => setFormIntervalS(e.target.value)}
                          className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40"
                        />
                        <span className="text-[10px] text-neutral-500 mt-0.5 block">秒</span>
                      </div>
                    </div>
                  )}
                  {formType === 'once' && (
                    <div>
                      <input
                        type="number"
                        min="1"
                        value={formOnceDelay}
                        onChange={(e) => setFormOnceDelay(e.target.value)}
                        className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40"
                      />
                      <span className="text-[10px] text-neutral-500 mt-0.5 block">延迟秒数</span>
                    </div>
                  )}
                </div>

                {/* Params */}
                <div>
                  <label className="block text-xs text-neutral-400 mb-1.5">参数 (JSON)</label>
                  <textarea
                    value={formParams}
                    onChange={(e) => setFormParams(e.target.value)}
                    rows={3}
                    placeholder="{}"
                    className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg text-neutral-200 font-mono placeholder:text-neutral-600 focus:outline-none focus:ring-1 focus:ring-indigo-500/40 focus:border-indigo-500/40 resize-none"
                  />
                </div>
              </div>

              <div className="p-5 border-t border-neutral-800 flex justify-end gap-3">
                <button
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 text-sm text-neutral-400 hover:text-neutral-200 transition-colors"
                >
                  取消
                </button>
                <button
                  onClick={handleCreate}
                  disabled={!formName.trim() || creating}
                  className="px-4 py-2 text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg transition-colors"
                >
                  {creating ? '创建中...' : '创建'}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
