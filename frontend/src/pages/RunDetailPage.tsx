import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { runsAPI, runLabels, errorText, type RunEvent } from '../services/runs';
import { usePolling } from '../hooks/usePolling';
import { useInbox } from '../store/inbox';
import FetchState from '../components/FetchState';

export default function RunDetailPage() {
  const { runId = '' } = useParams();
  return <TaskDetail key={runId} runId={runId} />;
}

function TaskDetail({ runId }: { runId: string }) {
  const load = useCallback((signal: AbortSignal) => runsAPI.get(runId, signal), [runId]);
  const loadArtifacts = useCallback((signal: AbortSignal) => runsAPI.artifacts(runId, signal), [runId]);
  const { data, error, loading, updatedAt, refresh } = usePolling(load, 5000);
  const artifacts = usePolling(loadArtifacts, 15000);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [eventError, setEventError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [preview, setPreview] = useState<{ name: string; value: unknown }>();
  const timelineRefresh = useRef<() => Promise<void>>(async () => {});
  useEffect(() => {
    const controller = new AbortController();
    let cursor = 0, pending = false;
    const read = async () => {
      if (pending || controller.signal.aborted) return;
      pending = true;
      try {
        const result = await runsAPI.timeline(runId, cursor, controller.signal);
        if (controller.signal.aborted) return;
        cursor = result.next_cursor;
        setEvents(prev => [...prev, ...result.data]); setHasMore(result.has_more); setEventError('');
      } catch (e) { if (!controller.signal.aborted) setEventError(errorText(e)); }
      finally { pending = false; }
    };
    timelineRefresh.current = read;
    void read();
    const timer = setInterval(() => { if (!document.hidden) void read(); }, 5000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [runId]);
  const act = async (action: 'approve' | 'reject' | 'cancel') => {
    if (busy) return;
    setBusy(true); setActionError('');
    try { await runsAPI.act(runId, action); await refresh(); void useInbox.getState().refresh(); }
    catch (e) { setActionError(errorText(e)); }
    finally { setBusy(false); }
  };
  const artifact = async (id: string, name: string, download: boolean) => {
    setActionError('');
    try {
      const value = await runsAPI.artifact(runId, id);
      if (!download) { setPreview({ name, value }); return; }
      const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }));
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = `${name}-${id}.json`; anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) { setActionError(errorText(e)); }
  };
  const run = data;
  const items = run?.result.items || run?.result.proposal?.items || run?.checkpoint.proposal?.items || [];
  const orders = run?.result.orders || run?.checkpoint.orders || [];
  const eventNames: Record<string, string> = { run: '任务创建', thinking: '分析进度', progress: '执行进度', routing: '分配处理', intent: '理解需求', tools_used: '数据与工具',
    content: '回答内容', done: '任务完成', error: '执行失败', cancelled: '任务取消', waiting_approval: '等待审批', actions: '操作建议', data_card: '分析数据', suggestions: '后续建议', work: '业务记录' };
  return <div className="space-y-4 pb-6">
    <Link to="/execution" className="text-sm text-brand-400">← 任务记录</Link>
    <FetchState {...{ error, loading, updatedAt }} onRetry={() => void refresh()} />
    {run && <>
      <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-4 space-y-3">
        <div className="flex flex-wrap justify-between gap-2"><h1 className="text-lg font-semibold text-neutral-100 break-words">{run.prompt}</h1>
          <span role="status" className="text-sm text-brand-300">{run.cancel_requested && run.status === 'running' ? '正在取消，等待执行端确认' : runLabels[run.status] || run.status}</span></div>
        <p className="text-xs text-neutral-500 break-all">{run.id} · {new Date(run.created_at * 1000).toLocaleString('zh-CN')}</p>
        {run.error && <p role="alert" className="text-sm text-warning-300">{run.error}</p>}
        {run.status === 'verification_required' && <div className="space-y-2"><p className="text-sm text-warning-300">执行结果尚未确认。请核对下方回执和业务记录，确认实际发生的操作后再继续处理。</p>
          <Link to={run.mode === 'replenishment' ? '/supply-chain?tab=purchase' : '/approval'} className="text-xs text-brand-400 underline">查看业务记录</Link>
          <details className="text-xs text-neutral-400"><summary className="cursor-pointer">核对当前执行回执</summary><pre className="mt-2 whitespace-pre-wrap break-all">{JSON.stringify(run.result, null, 2)}</pre></details></div>}
        {actionError && <p role="alert" className="text-sm text-danger-400">{actionError}</p>}
        <div className="flex flex-wrap gap-2">
          {run.status === 'waiting_approval' && <><button disabled={busy} onClick={() => void act('approve')} className="btn-primary disabled:opacity-50">批准并保存采购草稿</button>
            <button disabled={busy} onClick={() => void act('reject')} className="btn-secondary disabled:opacity-50">拒绝</button></>}
          {['queued', 'running'].includes(run.status) && <button disabled={busy || run.cancel_requested} onClick={() => void act('cancel')} className="btn-secondary disabled:opacity-50">{busy ? '提交中…' : run.cancel_requested ? '取消请求已受理' : '取消任务'}</button>}
          {run.mode === 'replenishment' && ['completed', 'failed', 'cancelled'].includes(run.status) && <Link to={`/execution?product=${encodeURIComponent(String(run.context.product_id || ''))}&warehouse=${encodeURIComponent(String(run.context.warehouse || ''))}`} className="btn-secondary">重新分析当前数据</Link>}
        </div>
        {run.mode === 'replenishment' && <p className="text-xs text-neutral-400">批准后保存本系统的采购草稿，向供应商下单需后续处理。</p>}
      </div>
      {(run.result.summary || run.result.response) && <div className="rounded-xl border border-neutral-800 p-4 prose prose-invert prose-sm max-w-none overflow-x-auto"><ReactMarkdown remarkPlugins={[remarkGfm]}>{run.result.summary || run.result.response || ''}</ReactMarkdown></div>}
      {!!items.length && <section className="rounded-xl border border-neutral-800 p-4"><h2 className="text-sm text-neutral-200 mb-3">补货提案与数据依据</h2><div className="overflow-x-auto"><table className="w-full min-w-[650px] text-xs text-left">
        <thead className="text-neutral-400"><tr>{['商品 / 仓库', '现有库存', '在途', '建议量', '预计成本', '依据'].map(name => <th key={name} scope="col" className="py-2 pr-4">{name}</th>)}</tr></thead>
        <tbody>{items.map((item, i) => <tr key={`${item.product_id}:${item.warehouse}:${i}`} className="border-t border-neutral-800 text-neutral-300">
          <td className="py-3 pr-4">{item.product_name}<br />{item.product_id} / {item.warehouse || '默认仓库'}</td><td>{item.expected_quantity}</td><td>{item.in_transit}</td><td>{item.quantity}</td>
          <td>{item.estimated_cost == null ? '待补充' : `${item.estimated_cost.toFixed(2)}（币种待确认）`}</td>
          <td className="max-w-64 py-2">{item.basis}<p className="text-neutral-500">{item.evidence.window_days} 天 / {item.evidence.order_count} 单 / {item.evidence.units_sold} 件</p><p className="text-neutral-500">采集于 {item.evidence.observed_at}</p></td>
        </tr>)}</tbody></table></div></section>}
      {!!orders.length && <section className="rounded-xl border border-neutral-800 p-4"><h2 className="text-sm text-neutral-200 mb-2">采购回执</h2>{orders.map(order =>
        <p key={order.order_id} className="text-sm text-neutral-300 py-1"><Link to={`/supply-chain?tab=purchase&order=${encodeURIComponent(order.order_id)}`} className="text-brand-400 underline">{order.order_id}</Link> · {order.verified ? '已核验采购草稿' : '待核验'}{order.cost_unknown ? ' · 单价待补充' : ''}</p>)}</section>}
      <section className="rounded-xl border border-neutral-800 p-4 space-y-3"><h2 className="text-sm text-neutral-200">任务产物</h2>
        <FetchState error={artifacts.error} loading={artifacts.loading} onRetry={() => void artifacts.refresh()} />
        {artifacts.data && !artifacts.data.length && <p className="text-xs text-neutral-500">尚无已保存的产物</p>}
        {artifacts.data?.map(item => <div key={item.id} className="flex flex-wrap items-center gap-3 text-xs"><span className="text-neutral-300">{item.kind === 'proposal' ? '补货提案' : item.kind === 'result' ? '执行结果' : item.kind}</span>
          <button onClick={() => void artifact(item.id, item.kind, false)} className="text-brand-400 underline">预览</button><button onClick={() => void artifact(item.id, item.kind, true)} className="text-brand-400 underline">下载 JSON</button></div>)}
        {preview && <details open><summary className="text-xs text-neutral-300 cursor-pointer">{preview.name}</summary><pre className="mt-2 text-xs text-neutral-400 max-h-80 overflow-auto whitespace-pre-wrap break-all">{JSON.stringify(preview.value, null, 2)}</pre></details>}
        {run.result.usage && <p className="text-xs text-neutral-400">模型调用 {run.result.usage.model_calls} 次 · 工具调用 {run.result.usage.tool_calls} 次{run.result.usage.estimated_tokens != null ? ` · 估算 tokens ${run.result.usage.estimated_tokens}` : ''}</p>}
      </section>
    </>}
    <section className="rounded-xl border border-neutral-800 p-4"><h2 className="text-sm text-neutral-200 mb-3">执行时间线</h2>
      {eventError && <p role="alert" className="text-xs text-warning-300">{eventError} <button className="underline" onClick={() => void timelineRefresh.current()}>重试</button></p>}
      <ol className="space-y-3 max-h-[32rem] overflow-auto">{events.map(event => <li key={event.seq} className="border-l border-neutral-700 pl-3 text-xs">
        <p className="text-neutral-300">{eventNames[event.type] || event.type}<span className="text-neutral-500 ml-2">{new Date(event.created_at * 1000).toLocaleTimeString('zh-CN')} · #{event.seq}</span></p>
        {typeof event.content === 'string' && event.type !== 'content' && <p className="text-neutral-400 mt-1 whitespace-pre-wrap">{event.content}</p>}
        <details className="text-neutral-500 mt-1"><summary className="cursor-pointer">查看事件记录</summary><pre className="whitespace-pre-wrap break-all mt-1">{JSON.stringify(event, null, 2)}</pre></details>
      </li>)}</ol>
      {hasMore && <button className="text-sm text-brand-400 mt-3" onClick={() => void timelineRefresh.current()}>加载更多事件</button>}
    </section>
  </div>;
}
