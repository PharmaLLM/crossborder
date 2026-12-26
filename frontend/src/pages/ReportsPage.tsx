import { useState, useEffect } from 'react';
import { FileText, TrendingUp, Activity, Loader2 } from 'lucide-react';
import api from '../services/api';
import type { AgentTrace } from '../types';

export default function ReportsPage() {
  const [metrics, setMetrics] = useState<Record<string, unknown>>({});
  const [traces, setTraces] = useState<AgentTrace[]>([]);
  const [loading, setLoading] = useState(true);
  const [business, setBusiness] = useState<Record<string, any>>({});
  const [definitions, setDefinitions] = useState<Array<Record<string, string>>>([]);

  useEffect(() => {
    Promise.all([
      api.get('/observability/metrics').then(r => r.data?.data || r.data || {}).catch(() => ({})),
      api.get('/observability/traces?limit=10').then(r => r.data?.data || []).catch(() => []),
      api.get('/business-metrics/summary?days=30').then(r => r.data?.data || {}).catch(() => ({})),
      api.get('/business-metrics/definitions').then(r => r.data?.data || []).catch(() => []),
    ]).then(([m, t, b, d]) => {
      setMetrics(m);
      setTraces(t);
      setBusiness(b); setDefinitions(d);
      setLoading(false);
    });
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={24} className="animate-spin text-brand-400" />
      </div>

    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-neutral-100">运行报告</h1>
        <p className="text-sm text-neutral-400 mt-1">AI Agent 执行追踪与系统指标</p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: '总请求数', value: metrics.total_requests || 0, icon: Activity },
          { label: 'P95 延迟', value: `${Number(metrics.p95_latency_ms || 0).toFixed(0)}ms`, icon: TrendingUp },
          { label: '错误率', value: `${((Number(metrics.error_rate) || 0) * 100).toFixed(1)}%`, icon: FileText },
          { label: 'Token 消耗', value: Number(metrics.total_llm_tokens || 0).toLocaleString(), icon: FileText },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.label} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
              <div className="flex items-center gap-2 mb-2">
                <Icon size={16} className="text-brand-400" />
                <span className="text-xs text-neutral-500">{item.label}</span>
              </div>
              <p className="text-xl font-semibold text-neutral-100">{String(item.value)}</p>
            </div>
          );
        })}
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <h3 className="text-sm font-semibold text-neutral-200">经营口径与近 30 天结果</h3>
        <p className="text-xs text-neutral-500 mt-1">{business.methodology || '加载经营数据失败'}</p>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4 text-sm">
          <div><p className="text-neutral-500 text-xs">销售额（原币）</p><p className="text-neutral-100">{Object.entries(business.revenue_by_currency || {}).map(([currency, value]) => `${currency} ${value}`).join(' · ') || '暂无数据'}</p></div>
          <div><p className="text-neutral-500 text-xs">广告花费</p><p className="text-neutral-100">{business.ad_spend ?? '暂无数据'}</p></div>
          <div><p className="text-neutral-500 text-xs">ACOS / ROAS</p><p className="text-neutral-100">{business.acos == null ? '暂无数据' : `${business.acos}% / ${business.roas}x`}</p></div>
          <div><p className="text-neutral-500 text-xs">评论回复率</p><p className="text-neutral-100">{business.reply_rate == null ? '暂无数据' : `${business.reply_rate}%`}</p></div>
        </div>
        <p className="text-xs text-warning-300 mt-3">{business.contribution_profit_note}</p>
      </div>
      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <h3 className="text-sm font-semibold text-neutral-200 mb-3">指标字典</h3>
        <div className="space-y-2">{definitions.map((item) => <div key={item.id} className="text-xs border-b border-neutral-800 pb-2"><span className="text-neutral-200 font-medium">{item.name}</span><span className="text-neutral-500"> · {item.formula} · 来源：{item.source}</span><p className="text-warning-300 mt-1">{item.limits}</p></div>)}</div>
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-4">
        <h3 className="text-sm font-semibold text-neutral-200 mb-3">最近追踪</h3>
        {traces.length === 0 ? (
          <p className="text-sm text-neutral-500 py-8 text-center">暂无追踪数据</p>
        ) : (
          <div className="space-y-2">
            {traces.map((t) => (
              <div key={t.trace_id} className="flex items-center gap-3 text-xs p-2 rounded-lg hover:bg-neutral-800/50">
                <span className="text-neutral-600 font-mono w-16 truncate">{t.trace_id?.slice(-8)}</span>
                <span className="text-neutral-400 w-20">{t.agent_name}</span>
                <span className="text-neutral-500 flex-1 truncate">{t.user_input}</span>
                <span className="text-neutral-500 w-16 text-right">{t.latency_ms?.toFixed(0)}ms</span>
                {t.error ? (
                  <span className="text-danger-400 w-12 text-right">错误</span>
                ) : (
                  <span className="text-success-400 w-12 text-right">成功</span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
