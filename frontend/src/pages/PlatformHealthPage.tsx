import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { RefreshCw, Wifi, WifiOff } from 'lucide-react';
import { platformAPI } from '../services/api';

interface Platform {
  platform: string;
  connected: boolean;
  status: string;
  message?: string;
  last_sync?: string | null;
  capabilities?: Record<string, { implemented: boolean; note: string }>;
}
const labels: Record<string, string> = { get_orders: '订单读取', get_products: '商品读取', get_inventory: '库存读取', get_reviews: '评论读取', get_ad_campaigns: '广告读取', get_ad_metrics: '广告指标', reply_review: '评论回复', update_listing: '商品更新', update_price: '价格更新' };

export default function PlatformHealthPage() {
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const refresh = useCallback(async () => {
    try {
      const list = await platformAPI.list();
      const base: Platform[] = list.data || [];
      const results = await Promise.allSettled(base.map(item => platformAPI.getStatus(item.platform)));
      setPlatforms(base.map((item, index) => {
        const result = results[index];
        return result.status === 'fulfilled' ? { ...item, ...result.value.data } : { ...item, connected: false, message: '状态检查失败，请重试' };
      }));
      setError('');
    } catch { setError('平台状态加载失败，未将失败状态当作正常空数据。请重试。'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  const sync = async (platform: string) => {
    setBusy(platform);
    setNotice('');
    try {
      const response = await platformAPI.sync(platform);
      setNotice(response.success ? `${platform} 同步完成。${response.data?.scope || ''}` : response.error || '部分同步失败，请查看数据采集记录');
      await refresh();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string; message?: string } } }).response?.data;
      setNotice(detail?.detail || detail?.message || '同步失败，请查看连接与数据采集记录');
    } finally { setBusy(''); }
  };
  return <div className="space-y-5">
    <div className="flex items-center justify-between"><div><h1 className="text-xl font-semibold text-neutral-100">平台连接与能力</h1><p className="text-sm text-neutral-400 mt-1">按具体能力检查接入；未接入时可导入文件或人工处理。</p></div><button onClick={refresh} className="text-sm text-brand-400 flex gap-1"><RefreshCw size={16} />刷新状态</button></div>
    {error && <p role="alert" className="text-red-400 text-sm">{error}</p>}
    {notice && <p role="status" className="text-warning-300 text-sm rounded-lg bg-neutral-800 p-3">{notice}</p>}
    {loading && <p className="text-neutral-400">检查连接中…</p>}
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{platforms.map(item => <article key={item.platform} className="rounded-xl border border-neutral-800 bg-neutral-900 p-5 space-y-4">
      <div className="flex justify-between items-center"><h2 className="text-lg font-semibold text-neutral-100">{item.platform}</h2><span className={`text-xs flex items-center gap-1 ${item.connected ? 'text-emerald-400' : 'text-warning-400'}`}>{item.connected ? <Wifi size={15} /> : <WifiOff size={15} />}{item.connected ? '连接检查通过' : item.status === 'unsupported' ? '尚未接入' : '连接不可用'}</span></div>
      {item.message && <p className="text-xs text-neutral-400 break-words">{item.message}</p>}
      <p className="text-xs text-neutral-400">最近成功同步：{item.last_sync ? new Date(item.last_sync).toLocaleString('zh-CN') : '暂无成功记录'}</p>
      <ul className="space-y-2">{Object.entries(item.capabilities || {}).map(([name, value]) => <li key={name} className="flex justify-between gap-2 text-xs"><span className="text-neutral-300">{labels[name] || name}</span><span title={value.note} className={value.implemented ? 'text-brand-300' : 'text-neutral-500'}>{value.implemented ? '已实现 · 权限待验证' : '未接入'}</span></li>)}</ul>
      <div className="flex flex-wrap gap-3 text-xs"><Link to="/settings" className="text-brand-400 underline">配置连接</Link><Link to="/data-acquisition" className="text-brand-400 underline">查看同步任务</Link><button disabled={!item.connected || Boolean(busy)} onClick={() => sync(item.platform)} className="text-brand-400 disabled:opacity-30">{busy === item.platform ? '同步中…' : '同步数据'}</button></div>
    </article>)}</div>
  </div>;
}
