import { useState, useCallback } from 'react';
import { Shield, Clock, AlertTriangle, RefreshCw } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { useInbox } from '../store/inbox';
import api, { approvalAPI } from '../services/api';
import { usePolling } from '../hooks/usePolling';
import FetchState from '../components/FetchState';
import { errorText } from '../services/runs';
import type { ApprovalItem } from '../types';

const labels: Record<string, string> = { all: '全部', pending: '待审批', approved: '已批准', rejected: '已拒绝', timeout: '已过期', auto_approved: '自动批准' };
const risks: Record<string, string> = { low: '低风险', medium: '中风险', high: '高风险', critical: '严重风险' };

export default function ApprovalPage() {
  const [params] = useSearchParams();
  const requestId = params.get('request');
  const [filter, setFilter] = useState('pending');
  const [offset, setOffset] = useState(0);
  const [processing, setProcessing] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [notes, setNotes] = useState<Record<string, string>>({});

  const load = useCallback(async (signal: AbortSignal) => {
    if (requestId) {
      const response = await api.get<{ data: ApprovalItem }>(`/approval/requests/${encodeURIComponent(requestId)}`, { signal });
      return { data: [response.data.data], total: 1, pending_count: 0 };
    }
    const response = await api.get<{ success: boolean; data: ApprovalItem[]; total: number; pending_count: number; error?: string }>('/approval/requests', {
      params: { status: filter, offset, limit: 50 }, signal,
    });
    if (!response.data.success) throw new Error(response.data.error || '无法加载审批记录');
    return response.data;
  }, [filter, offset, requestId]);
  const { data, loading, error: readError, updatedAt, refresh } = usePolling(load);
  const items = data?.data || [], total = data?.total || 0;

  const resolve = async (id: string, approve: boolean) => {
    if (processing) return;
    setProcessing(id);
    setNotice('');
    try {
      const response = approve ? await approvalAPI.approve(id, 'admin', notes[id] || '') : await approvalAPI.reject(id, 'admin', notes[id] || '');
      if (!response.success) throw new Error(response.error || '处理失败');
      const execution = response.data?.execution;
      setNotice(!approve ? '已拒绝，记录已保存' : execution?.ok ? execution.message || '已批准，本地操作完成'
        : `审批已批准，但业务未完成：${execution?.error || '等待执行核验'}`);
      await refresh();
      void useInbox.getState().refresh();
    } catch (err) {
      setError(errorText(err));
    } finally { setProcessing(''); }
  };

  return <div className="space-y-5">
    <div className="flex justify-between items-start gap-4">
      <div><h1 className="text-xl font-semibold text-neutral-100">审批与执行结果</h1>
        <p className="text-sm text-neutral-400 mt-1">审批通过后单独核验业务结果。当前为本地单团队工作区。</p></div>
      <button onClick={refresh} className="btn-secondary text-sm flex gap-2 items-center"><RefreshCw size={15} />刷新</button>
    </div>
    {requestId ? <Link to="/approval" className="text-sm text-brand-400">← 全部审批记录</Link> : <p className="text-sm text-warning-400">{data ? `${data.pending_count} 个待审批` : "审批数量暂不可用"}</p>}
    {!requestId && <div className="flex flex-wrap gap-2">{Object.entries(labels).map(([key, label]) => <button key={key}
      onClick={() => { setFilter(key); setOffset(0); }}
      className={`px-3 py-1.5 rounded-lg text-xs ${filter === key ? 'bg-brand-600 text-white' : 'bg-neutral-800 text-neutral-400'}`}>{label}</button>)}</div>}
    <FetchState error={readError} loading={loading} updatedAt={updatedAt} onRetry={() => void refresh()} />
    {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
    {notice && <p role="status" className="text-sm text-warning-300 bg-neutral-800 rounded-lg p-3">{notice}</p>}
    {loading ? <p className="text-neutral-400">加载中…</p> : items.length === 0 && readError ? <p className="text-neutral-400">审批记录暂不可用</p> : items.length === 0 ? <div className="p-12 text-center text-neutral-400"><Shield className="mx-auto mb-3" />暂无符合条件的审批</div> :
      items.map(item => <article key={item.id} className="rounded-xl border border-neutral-800 bg-neutral-900 p-5 space-y-3">
        <div className="flex flex-wrap gap-2 text-xs"><span className="text-warning-400">{risks[item.risk_level]}</span><span className="text-neutral-400">{item.agent}</span><span className="text-brand-300">{labels[item.status] || item.status}</span></div>
        <p className="text-sm text-neutral-100">{item.description}</p>
        <p className="text-xs text-neutral-500">{item.id} · {new Date(item.created_at * 1000).toLocaleString('zh-CN')}</p>
        <details className="text-xs text-neutral-400"><summary className="cursor-pointer">核对操作参数</summary><pre className="mt-2 whitespace-pre-wrap break-all">{JSON.stringify(item.params || {}, null, 2)}</pre></details>
        {item.resolution_note && <p className="text-xs text-neutral-400">审批意见：{item.resolution_note}</p>}
        {item.resolved_by && <p className="text-xs text-neutral-500">处理人：{item.resolved_by}</p>}
        {item.status === 'approved' && <div className={`text-sm flex items-start gap-2 ${item.execution?.ok ? 'text-emerald-400' : 'text-warning-400'}`}>
          {item.execution?.ok ? <Shield size={16} /> : <AlertTriangle size={16} />}
          <span>{item.execution?.message || item.execution?.error || '已批准，尚无执行回执。请核对后继续执行。'}</span>
        </div>}
        {item.status === 'approved' && !item.execution && <button disabled={Boolean(processing)} onClick={() => resolve(item.id, true)} className="text-sm text-brand-400 disabled:opacity-50">继续执行已批准操作</button>}
        {item.status === 'pending' && <>
          <textarea aria-label="审批意见" value={notes[item.id] || ''} onChange={e => setNotes(prev => ({ ...prev, [item.id]: e.target.value }))}
            placeholder="审批意见（可选）" className="w-full rounded-lg bg-neutral-800 border border-neutral-700 p-2 text-sm" />
          <div className="flex gap-3"><button disabled={Boolean(processing)} onClick={() => resolve(item.id, true)} className="px-4 py-2 bg-green-500/15 text-green-400 text-sm rounded-lg disabled:opacity-50">{processing === item.id ? <Clock size={15} /> : '批准并执行'}</button>
            <button disabled={Boolean(processing)} onClick={() => resolve(item.id, false)} className="px-4 py-2 bg-red-500/15 text-red-400 text-sm rounded-lg disabled:opacity-50">拒绝</button></div>
        </>}
      </article>)}
    <div className="flex justify-between items-center text-xs text-neutral-400"><span>{data ? `共 ${total} 条` : "—"}</span><div className="flex gap-3">
      <button disabled={offset === 0} onClick={() => setOffset(value => Math.max(0, value - 50))} className="disabled:opacity-30">上一页</button>
      <button disabled={offset + 50 >= total} onClick={() => setOffset(value => value + 50)} className="disabled:opacity-30">下一页</button></div></div>
  </div>;
}
