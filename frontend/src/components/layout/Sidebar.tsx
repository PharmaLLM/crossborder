import { memo, useState } from 'react';
import { navItems, navPathMap, navigationGroups } from '../../data/navItems';
import { useAppStore } from '../../store';
import type { BadgeCounts } from '../../store';
import {
  LayoutDashboard, Bot, Workflow, MessageCircle, MessageSquare,
  TrendingUp, Zap, Package, Sparkles, Settings, Users, Shield,
  BookOpen, Eye, BarChart3, Video, GitBranch,
  ShoppingCart, RotateCcw, Crosshair, Calculator, Search,
  FlaskConical, Share2, BarChart2, UserCheck, ShieldCheck,
  Database, Wifi, GitCompare, Clock, Network,
  // F8/F10/F11/F15: 新增页面图标
  Lightbulb, FileSearch, Building2, Brain,
  // v2.1.0: Skill Market 图标
  Store,
  // v2.1.0: Agentic Landing Page 图标
  FileJson, ChevronDown,
} from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';

const iconMap: Record<string, typeof LayoutDashboard> = {
  LayoutDashboard,
  Bot,
  Workflow,
  MessageCircle,
  MessageSquare,
  TrendingUp,
  Zap,
  Package,
  Sparkles,
  Settings,
  Users,
  Shield,
  BookOpen,
  Eye,
  BarChart3,
  Video,
  GitBranch,
  ShoppingCart,
  RotateCcw,
  Crosshair,
  Calculator,
  Search,
  FlaskConical,
  Share2,
  BarChart2,
  UserCheck,
  ShieldCheck,
  Database,
  Wifi,
  GitCompare,
  Clock,
  Network,
  Lightbulb,
  FileSearch,
  Building2,
  Brain,
  Store,
  FileJson,
  ChevronDown,
};

const badgeFieldMap: Record<string, keyof BadgeCounts> = {
  // 修复: comments 侧边栏项应展示待回复评论数,而非客服工单数(语义错误)
  comments: 'pendingComments',
  'supply-chain': 'lowStock',
};

function Sidebar({ mobile = false, onNavigate }: { mobile?: boolean; onNavigate?: () => void }) {
  // 使用 selector 订阅 badges，避免其他 store 变化引起重渲染
  const badges = useAppStore((s) => s.badges);
  const location = useLocation();
  const currentPath = location.pathname.startsWith('/tasks/') ? 'execution' : location.pathname.slice(1) || 'dashboard';

  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const byId = new Map(navItems.map((item) => [item.id, item]));

  return (
    <aside className={`${mobile ? "w-full h-full" : "hidden md:flex w-72 shrink-0"} bg-neutral-900 border-r border-neutral-800 shadow-card flex flex-col relative overflow-hidden`}>
      <div className="absolute top-0 left-0 w-full h-48 bg-gradient-to-br from-brand-500/5 to-primary-500/5 blur-3xl pointer-events-none" />

      <div className="relative z-10 p-4 md:p-5 border-b border-neutral-800">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 bg-gradient-to-br from-brand-500 to-brand-600 rounded-lg shadow-brand ring-2 ring-brand-900/50 flex items-center justify-center flex-shrink-0">
            <Zap size={18} className="text-white" />
          </div>
          <span className="font-display font-bold text-xl tracking-tight text-neutral-100 block">
            CrossBorder
          </span>
        </div>
      </div>

      <nav className="relative z-10 flex-1 p-3 space-y-1 overflow-y-auto" aria-label="业务导航">
        {navigationGroups.map((group) => {
          const GroupIcon = iconMap[group.icon];
          const isGroupActive = group.items.includes(currentPath as never);
          const isExpanded = expanded[group.id] ?? isGroupActive;
          const primaryPath = navPathMap[group.primary] || `/${group.primary}`;
          return <div key={group.id} className="rounded-lg">
            <div className={`flex items-center ${isGroupActive ? 'bg-brand-500/10 rounded-lg' : ''}`}>
              <Link onClick={onNavigate} to={primaryPath} className="flex min-w-0 flex-1 items-center gap-3 px-3 py-2.5 text-sm font-medium text-neutral-200 hover:text-white">
                <GroupIcon size={19} className="flex-shrink-0 text-brand-400" /><span className="block truncate">{group.label}</span>
              </Link>
              <button onClick={() => setExpanded(prev => ({ ...prev, [group.id]: !isExpanded }))} className="flex mr-1 p-2 text-neutral-500 hover:text-neutral-200" aria-expanded={isExpanded} aria-label={`${isExpanded ? "收起" : "展开"}${group.label}`}><ChevronDown size={15} className={isExpanded ? 'rotate-180 transition-transform' : 'transition-transform'} /></button>
            </div>
            {isExpanded && <div className="block ml-4 mb-2 border-l border-neutral-800 pl-2 space-y-0.5">
              {group.items.map((id) => {
                const item = byId.get(id); if (!item) return null;
                const Icon = iconMap[item.icon]; const path = navPathMap[item.id] || `/${item.id}`; const active = currentPath === item.id;
                const badgeField = badgeFieldMap[item.id]; const badgeValue = badgeField ? badges[badgeField] : 0;
                return <Link onClick={onNavigate} aria-current={active ? "page" : undefined} key={item.id} to={path} className={`nav-link w-full text-xs ${active ? 'nav-link-active' : ''}`}><Icon size={16} /><span className="flex-1 text-left">{item.label}</span>{badgeValue > 0 && <span className="w-5 h-5 bg-danger-500 text-white text-[10px] rounded-full flex items-center justify-center">{badgeValue > 9 ? '9+' : badgeValue}</span>}</Link>;
              })}
            </div>}
          </div>;
        })}
      </nav>

      <div className="relative z-10 border-t border-neutral-800">
        <div className="flex items-center gap-3 px-3 py-2 border-t border-neutral-800/50">
          <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-brand-500 via-primary-500 to-warning-500 border-2 border-neutral-800 shadow-md ring-2 ring-brand-900/50 flex-shrink-0" />
          <div className="block flex-1 min-w-0">
            <p className="text-sm font-medium text-neutral-100 truncate">Admin</p>
          </div>
        </div>
      </div>
    </aside>
  );
}

export default memo(Sidebar);
