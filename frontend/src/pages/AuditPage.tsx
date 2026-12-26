import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  FileSearch, ShieldAlert, CheckCircle2, AlertTriangle, Loader2, Download, RefreshCw, ChevronDown,
} from 'lucide-react';
import { auditAPI } from '../services/api';
import { useAppStore } from '../store';
import type { AuditLog, ComplianceReport } from '../types';

const RISK_LEVEL_CONFIG: Record<string, { label: string; color: string }> = {
  low: { label: '低', color: 'text-green-400 bg-green-500/15' },
  medium: { label: '中', color: 'text-warning-400 bg-warning-500/15' },
  high: { label: '高', color: 'text-orange-400 bg-orange-500/15' },
  critical: { label: '严重', color: 'text-red-400 bg-red-500/15' },
};

export default function AuditPage() {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [report, setReport] = useState<ComplianceReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [verifying, setVerifying] = useState<Record<number, boolean>>({});
  const [filterAgent, setFilterAgent] = useState('');
  const [filterRisk, setFilterRisk] = useState('');
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [days, setDays] = useState(30);
  const addToast = useAppStore((s) => s.addToast);

  const fetchLogs = useCallback(async () => {
    setLoading(true);
    try {
      const filters: Record<string, unknown> = { limit: 100 };
      if (filterAgent) filters.agent = filterAgent;
      if (filterRisk) filters.risk_level = filterRisk;
      const res = await auditAPI.getLogs(filters);
      const data = (res as { logs?: AuditLog[] })?.logs || (Array.isArray(res) ? res : []);
      setLogs(data);
    } catch (err) {
      console.error('Fetch logs failed:', err);
      setLogs([]);
    } finally {
      setLoading(false);
    }
  }, [filterAgent, filterRisk]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  // F10: 生成合规报告
  const handleGenerateReport = async () => {
    setGenerating(true);
    try {
      const res = await auditAPI.getComplianceReport(days);
      const data = (res as { success?: boolean; data?: ComplianceReport })?.data || (res as ComplianceReport);
      setReport(data);
      addToast({
        type: 'action',
        title: '合规报告已生成',
        message: `分析周期 ${days} 天,合规评分 ${data?.compliance_score ?? 'N/A'}`,
      });
    } catch (err) {
      console.error('Generate report failed:', err);
      addToast({ type: 'alert', title: '生成失败', message: '请稍后重试' });
    } finally {
      setGenerating(false);
    }
  };

  // F10: 校验单条日志完整性
  const handleVerify = async (logId: number) => {
    setVerifying((prev) => ({ ...prev, [logId]: true }));
    try {
      const res = await auditAPI.verifyIntegrity(logId);
      const verified = (res as { verified?: boolean; valid?: boolean })?.verified ?? (res as { valid?: boolean })?.valid ?? true;
      setLogs((prev) => prev.map((l) => l.id === logId ? { ...l, verified } : l));
      addToast({
        type: verified ? 'action' : 'alert',
        title: verified ? '校验通过' : '校验失败',
        message: `日志 #${logId} 完整性${verified ? '正常' : '异常'}`,
      });
    } catch (err) {
      console.error('Verify failed:', err);
      addToast({ type: 'alert', title: '校验失败', message: '网络错误' });
    } finally {
      setVerifying((prev) => ({ ...prev, [logId]: false }));
    }
  };

  const handleExport = () => {
    const content = JSON.stringify(logs, null, 2);
    const blob = new Blob([content], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `audit-logs-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
    addToast({ type: 'action', title: '导出成功', message: `已导出 ${logs.length} 条日志` });
  };

  const uniqueAgents = [...new Set(logs.map((l) => l.agent))];
  const criticalCount = logs.filter((l) => l.risk_level === 'critical').length;
  const highCount = logs.filter((l) => l.risk_level === 'high').length;
  const verifiedCount = logs.filter((l) => l.verified === true).length;
  const verifyRate = logs.length > 0 ? ((verifiedCount / logs.length) * 100).toFixed(1) : '0.0';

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

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">审计日志</h1>
          <p className="text-sm text-neutral-400 mt-1">操作审计、合规报告与完整性校验</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleExport}
            className="flex items-center gap-1.5 px-3 py-2 bg-neutral-800 text-neutral-300 text-xs font-medium rounded-lg hover:bg-neutral-700 transition-colors"
          >
            <Download size={14} /> 导出
          </button>
          <button
            onClick={fetchLogs}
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
            <p className="text-xs text-neutral-400">日志总数</p>
            <FileSearch size={14} className="text-brand-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-100 mt-1">{logs.length}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">严重事件</p>
            <ShieldAlert size={14} className="text-red-400" />
          </div>
          <p className="text-lg font-semibold text-red-400 mt-1">{criticalCount}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">高风险操作</p>
            <AlertTriangle size={14} className="text-orange-400" />
          </div>
          <p className="text-lg font-semibold text-orange-400 mt-1">{highCount}</p>
        </div>
        <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-neutral-400">完整性校验通过率</p>
            <CheckCircle2 size={14} className="text-green-400" />
          </div>
          <p className="text-lg font-semibold text-green-400 mt-1">{verifyRate}%</p>
        </div>
      </div>

      {/* 过滤器 */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <div className="flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[180px]">
            <label className="text-xs text-neutral-400 mb-1 block">Agent 过滤</label>
            <select
              value={filterAgent}
              onChange={(e) => setFilterAgent(e.target.value)}
              className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
            >
              <option value="">全部</option>
              {uniqueAgents.map((a) => (
                <option key={a} value={a}>{a}</option>
              ))}
            </select>
          </div>
          <div className="flex-1 min-w-[180px]">
            <label className="text-xs text-neutral-400 mb-1 block">风险等级</label>
            <select
              value={filterRisk}
              onChange={(e) => setFilterRisk(e.target.value)}
              className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
            >
              <option value="">全部</option>
              <option value="low">低</option>
              <option value="medium">中</option>
              <option value="high">高</option>
              <option value="critical">严重</option>
            </select>
          </div>
          <div className="flex-1 min-w-[120px]">
            <label className="text-xs text-neutral-400 mb-1 block">报告周期</label>
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="w-full px-3 py-2 bg-neutral-800 border border-neutral-700 rounded-lg text-sm focus:outline-none focus:ring-1 focus:ring-brand-500/30 text-neutral-200"
            >
              <option value={7}>7 天</option>
              <option value={30}>30 天</option>
              <option value={90}>90 天</option>
            </select>
          </div>
          <button
            onClick={handleGenerateReport}
            disabled={generating}
            className="flex items-center gap-2 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 disabled:opacity-50 transition-colors"
          >
            {generating ? <Loader2 size={14} className="animate-spin" /> : <FileSearch size={14} />}
            生成合规报告
          </button>
        </div>
      </div>

      {/* 合规报告 */}
      {report && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4"
        >
          <div className="flex items-center gap-2 mb-3">
            <FileSearch size={16} className="text-brand-400" />
            <h3 className="text-sm font-semibold text-neutral-200">合规报告</h3>
            <span className="ml-auto text-[10px] text-neutral-500">
              周期: {report.period_days} 天 · 生成时间: {new Date(report.generated_at).toLocaleString()}
            </span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-3">
            <div className="p-2 bg-neutral-800/50 rounded-lg">
              <p className="text-[10px] text-neutral-500">总操作数</p>
              <p className="text-sm font-semibold text-neutral-200">{report.total_operations}</p>
            </div>
            <div className="p-2 bg-neutral-800/50 rounded-lg">
              <p className="text-[10px] text-neutral-500">严重事件</p>
              <p className="text-sm font-semibold text-red-400">{report.critical_events}</p>
            </div>
            <div className="p-2 bg-neutral-800/50 rounded-lg">
              <p className="text-[10px] text-neutral-500">高风险操作</p>
              <p className="text-sm font-semibold text-orange-400">{report.high_risk_operations}</p>
            </div>
            <div className="p-2 bg-neutral-800/50 rounded-lg">
              <p className="text-[10px] text-neutral-500">合规评分</p>
              <p className="text-sm font-semibold text-green-400">{report.compliance_score.toFixed(1)}</p>
            </div>
          </div>
          {report.violations.length > 0 && (
            <div>
              <p className="text-xs text-neutral-400 mb-2">违规明细</p>
              <div className="space-y-1.5">
                {report.violations.map((v, i) => (
                  <div key={i} className="flex items-center gap-2 p-2 bg-red-500/5 border border-red-500/20 rounded-lg">
                    <span className="text-xs text-red-400 font-medium">{v.type}</span>
                    <span className="text-[10px] text-neutral-500">×{v.count}</span>
                    <span className={`text-[10px] px-1.5 py-0.5 rounded ${RISK_LEVEL_CONFIG[v.severity.toLowerCase()]?.color || 'text-neutral-400 bg-neutral-800'}`}>
                      {v.severity}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </motion.div>
      )}

      {/* 日志列表 */}
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <h3 className="text-sm font-semibold text-neutral-200 mb-3">操作日志</h3>
        {logs.length === 0 ? (
          <p className="text-xs text-neutral-500 text-center py-8">暂无审计日志</p>
        ) : (
          <div className="space-y-1.5" style={{ contain: 'layout' }}>
            {logs.slice(0, 50).map((log) => {
              const cfg = RISK_LEVEL_CONFIG[log.risk_level || 'low'] || RISK_LEVEL_CONFIG.low;
              const expanded = expandedId === log.id;
              return (
                <div key={log.id} className="bg-neutral-800/50 rounded-lg overflow-hidden">
                  <div
                    className="flex items-center gap-3 p-2.5 cursor-pointer hover:bg-neutral-800 transition-colors"
                    onClick={() => setExpandedId(expanded ? null : log.id)}
                  >
                    <ChevronDown size={12} className={`text-neutral-500 transition-transform ${expanded ? 'rotate-90' : ''}`} />
                    <span className="text-[10px] text-neutral-500 flex-shrink-0">
                      {new Date(log.timestamp).toLocaleString()}
                    </span>
                    <span className="text-xs text-neutral-300 font-medium flex-shrink-0">{log.agent}</span>
                    <span className="text-xs text-neutral-400 flex-1 truncate">{log.action}</span>
                    <span className={`text-[10px] px-1.5 py-0.5 rounded ${cfg.color}`}>{cfg.label}</span>
                    {log.verified === true && <CheckCircle2 size={12} className="text-green-400 flex-shrink-0" />}
                    <button
                      onClick={(e) => { e.stopPropagation(); handleVerify(log.id); }}
                      disabled={verifying[log.id]}
                      className="text-[10px] text-neutral-500 hover:text-brand-400 disabled:opacity-50"
                    >
                      {verifying[log.id] ? '校验中' : '校验'}
                    </button>
                  </div>
                  {expanded && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      className="px-4 pb-2 border-t border-neutral-800"
                    >
                      <div className="grid grid-cols-2 gap-2 mt-2 text-xs">
                        <div><span className="text-neutral-500">资源类型:</span> <span className="text-neutral-300">{log.resource_type}</span></div>
                        <div><span className="text-neutral-500">资源 ID:</span> <span className="text-neutral-300">{log.resource_id}</span></div>
                        <div><span className="text-neutral-500">用户:</span> <span className="text-neutral-300">{log.user_id}</span></div>
                        <div><span className="text-neutral-500">哈希:</span> <span className="text-neutral-300 font-mono text-[10px]">{log.hash || 'N/A'}</span></div>
                      </div>
                      {log.details && Object.keys(log.details).length > 0 && (
                        <div className="mt-2">
                          <p className="text-[10px] text-neutral-500 mb-1">详情</p>
                          <pre className="text-[10px] text-neutral-400 bg-neutral-900/50 p-2 rounded overflow-x-auto">
                            {JSON.stringify(log.details, null, 2)}
                          </pre>
                        </div>
                      )}
                    </motion.div>
                  )}
                </div>
              );
            })}
            {logs.length > 50 && (
              <p className="text-[10px] text-neutral-600 text-center pt-2">
                仅显示前 50 条,共 {logs.length} 条 — 使用过滤器缩小范围
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
