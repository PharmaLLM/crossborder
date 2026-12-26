export default function FetchState({ error, loading, updatedAt, onRetry }: {
  error: string; loading?: boolean; updatedAt?: number; onRetry: () => void;
}) {
  return <div className="text-xs text-neutral-400" aria-live="polite">
    {loading && <p>正在加载…</p>}
    {error && <div role="alert" className="rounded-lg border border-warning-500/30 p-3 text-warning-300">
      {error}{updatedAt ? ' · 保留上次成功读取的数据' : ' · 数据暂不可用'}
      <button onClick={onRetry} className="ml-3 underline">重试</button>
    </div>}
    {updatedAt && <p className="mt-1">更新于 {new Date(updatedAt).toLocaleTimeString('zh-CN')}</p>}
  </div>;
}
