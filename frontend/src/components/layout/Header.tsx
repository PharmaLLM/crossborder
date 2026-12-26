import { memo } from 'react';
import { Wifi, WifiOff, Bell, Menu } from 'lucide-react';
import { useAppStore } from '../../store';
import { Link } from 'react-router-dom';
import { useInbox } from '../../store/inbox';
import NotificationPanel from './NotificationPanel';

function Header({ onOpenNav }: { onOpenNav: () => void }) {
  // 使用 selector 订阅频繁变化的字段，避免不必要的重渲染
  const wsConnected = useAppStore((s) => s.wsConnected);
  const badges = useAppStore((s) => s.badges);
  const showNotifications = useAppStore(s => s.showNotifications);
  const setShowNotifications = useAppStore(s => s.setShowNotifications);
  const inbox = useInbox(s => s.data);
  const inboxError = useInbox(s => s.error);

  const handleToggle = () => {
    setShowNotifications(!showNotifications);
  };

  return (
    <header className="h-16 bg-neutral-900/90 backdrop-blur-xl border-b border-neutral-800 shadow-md flex items-center justify-between px-5 md:px-6 sticky top-0 z-40">
      <div className="flex items-center gap-3">
        <button onClick={onOpenNav} aria-label="打开导航菜单" className="md:hidden p-2 text-neutral-200"><Menu size={22} /></button>
        <div className={`flex items-center gap-2 bg-neutral-800/60 border border-neutral-700/50 rounded-lg px-2 py-1`}>
          {wsConnected ? (
            <>
              <Wifi size={14} className="text-success-400" />
              <span className="text-xs text-neutral-300 hidden md:inline">实时通知已连接</span>
            </>
          ) : (
            <>
              <WifiOff size={14} className="text-neutral-500" />
              <span className="text-xs text-neutral-500 hidden md:inline">实时通知已断开</span>
            </>
          )}
        </div>
      </div>

      <div className="flex items-center gap-3 relative">
        <Link to="/inbox" className="text-xs text-brand-300 rounded-lg border border-neutral-700 px-3 py-2">待我处理 {inboxError || inbox?.errors.length || inbox?.truncated ? "· 待刷新" : inbox ? `(${inbox.total})` : "· 加载中"}</Link>
        <button
          onClick={handleToggle}
          className="relative p-2 rounded-lg text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200 transition-all duration-200"
          aria-label={`通知 ${badges.notifications > 0 ? `(${badges.notifications}条未读)` : ''}`}
        >
          <Bell size={20} />
          {badges.notifications > 0 && (
            <span className="absolute top-1 right-1 w-4 h-4 bg-danger-500 text-white text-[9px] font-bold rounded-full flex items-center justify-center shadow-md">
              {badges.notifications > 9 ? '9+' : badges.notifications}
            </span>
          )}
        </button>
        <NotificationPanel />
    </div>
  </header>
  );
}

export default memo(Header);
