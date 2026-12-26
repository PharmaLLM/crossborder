import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { runLabels } from '../services/runs';
import { useInbox } from '../store/inbox';
import FetchState from '../components/FetchState';

export default function InboxPage() {
  const { data, error, loading, updatedAt, refresh } = useInbox();
  useEffect(() => { void refresh(); }, [refresh]);
  const [filter, setFilter] = useState('all');
  const names = { task: 'AI 任务', approval: '操作审批', workflow: '工作流' };
  return <div className="space-y-4">
    <div className="flex flex-wrap justify-between gap-3"><div><h1 className="text-xl text-neutral-100 font-semibold">待我处理</h1>
      <p className="mt-1 text-sm text-neutral-400">集中审阅审批、核验回执和暂停的工作流。</p></div>
      <button onClick={() => void refresh()} className="btn-secondary">刷新</button></div>
    <FetchState {...{ error, loading, updatedAt }} onRetry={() => void refresh()} />
    {data && <>
      <p className="text-sm text-warning-300">{data.errors.length ? '已读取' : '共'} {data.total} 项待处理</p>
      {data.errors.map(e => <p key={e} role="alert" className="text-sm text-warning-300">{e}</p>)}
      {data.truncated && <p role="status" className="text-sm text-warning-300">部分队列超过展示上限，请到<Link to="/execution" className="underline">任务记录</Link>或<Link to="/approval" className="underline">审批页</Link>查看全部。</p>}
      <div className="flex flex-wrap gap-2">{Object.entries({ all: '全部', ...names }).map(([key, name]) =>
        <button key={key} aria-pressed={filter === key} onClick={() => setFilter(key)} className={`rounded-lg px-3 py-2 text-xs ${filter === key ? 'bg-brand-600 text-white' : 'bg-neutral-800 text-neutral-300'}`}>{name}</button>)}</div>
      {data.data.filter(item => filter === 'all' || item.source === filter).map(item =>
        <Link key={item.id} to={item.href} className="block rounded-xl border border-neutral-800 bg-neutral-900 p-4 hover:border-brand-500">
          <div className="flex flex-wrap gap-2 text-xs"><span className="text-neutral-400">{names[item.source]}</span><span className="text-warning-300">{runLabels[item.status]}</span></div>
          <p className="text-sm text-neutral-100 mt-2 break-words">{item.title}</p>
          {item.detail && <p className="text-xs text-neutral-400 mt-1">{item.detail}</p>}
          <p className="text-xs text-neutral-500 mt-2">{new Date(item.created_at * 1000).toLocaleString('zh-CN')} · 查看并处理 →</p>
        </Link>)}
      {!data.data.some(item => filter === 'all' || item.source === filter) && <p className="py-12 text-center text-neutral-400">{data.errors.length ? '已读取的队列中暂无符合条件的事项，其他队列尚未加载。' : '暂无待处理事项'}</p>}
    </>}
  </div>;
}
