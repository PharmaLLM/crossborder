import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Share2, Calendar, BarChart3, Plus, Send, Clock } from 'lucide-react';
import { useAppStore } from '../store';
import { socialAPI } from '../services/api';
import StatCard from '../components/StatCard';
import type { SocialAccount, SocialPost } from '../types';

export default function SocialPublisherPage() {
  const { addToast } = useAppStore();
  const [activeTab, setActiveTab] = useState<'accounts' | 'posts' | 'calendar' | 'performance'>('accounts');
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [posts, setPosts] = useState<SocialPost[]>([]);
  const [calendar, setCalendar] = useState<any[]>([]);
  const [performance, setPerformance] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const [showAddAccount, setShowAddAccount] = useState(false);
  const [newAccount, setNewAccount] = useState({ platform: 'tiktok', account_name: '', access_token: '' });
  const [showCreatePost, setShowCreatePost] = useState(false);
  const [newPost, setNewPost] = useState({ account_id: 0, content_type: 'post', title: '', body: '', hashtags: '' });

  useEffect(() => {
    Promise.all([
      socialAPI.listAccounts().catch(() => []),
      socialAPI.getCalendar().catch(() => []),
      socialAPI.getPerformance().catch(() => null),
    ]).then(([acc, cal, perf]) => {
      setAccounts(Array.isArray(acc) ? acc : acc.accounts || acc.data || []);
      setCalendar(Array.isArray(cal) ? cal : cal.events || cal.data || []);
      setPosts(Array.isArray(cal) ? cal : cal.events || cal.data || []);
      setPerformance(perf);
      setLoading(false);
    });
  }, []);

  useEffect(() => {
    if (accounts.length > 0 && newPost.account_id === 0) {
      setNewPost(prev => ({ ...prev, account_id: accounts[0].id }));
    }
  }, [accounts]);

  useEffect(() => {
    if (activeTab === 'posts' && posts.length === 0) {
      socialAPI.listAccounts().then(accs => {
        if (accs.length > 0) {
          socialAPI.getPerformance(accs[0].id).catch(() => null);
        }
      });
    }
  }, [activeTab]);

  const totalAccounts = accounts.length;
  const publishedPosts = posts.filter(p => p.status === 'published').length;
  const scheduledPosts = posts.filter(p => p.status === 'scheduled').length;
  const calendarCount = calendar.length;

  const handleAddAccount = () => {
    if (!newAccount.account_name.trim()) return;
    socialAPI.addAccount({ platform: newAccount.platform, account_name: newAccount.account_name, access_token: newAccount.access_token })
      .then(() => {
        setNewAccount({ platform: 'tiktok', account_name: '', access_token: '' });
        setShowAddAccount(false);
        socialAPI.listAccounts().then((res) => { setAccounts(Array.isArray(res) ? res : res.accounts || res.data || []); });
        addToast({ type: 'action', title: '账号已添加', message: `${newAccount.account_name} 已保存，发布能力尚未接入` });
      })
      .catch(() => {
        setShowAddAccount(false);
        addToast({ type: 'alert', title: '添加失败', message: '账号添加失败，请重试' });
      });
  };

  const handleCreatePost = () => {
    if (!newPost.body.trim() || !newPost.account_id) return;
    const hashtags = newPost.hashtags ? newPost.hashtags.split(',').map(t => t.trim()).filter(Boolean) : [];
    socialAPI.createPost({
      account_id: newPost.account_id,
      content_type: newPost.content_type,
      title: newPost.title || undefined,
      body: newPost.body,
      hashtags: hashtags.length > 0 ? hashtags : undefined,
    })
      .then(() => {
        setNewPost({ account_id: accounts[0]?.id || 0, content_type: 'post', title: '', body: '', hashtags: '' });
        setShowCreatePost(false);
        addToast({ type: 'action', title: '帖子已创建', message: '内容已保存为草稿' });
      })
      .catch(() => {
        addToast({ type: 'alert', title: '创建失败', message: '帖子创建失败，请重试' });
      });
  };

  const handlePublish = (postId: number) => {
    socialAPI.publishPost(postId)
      .then((result) => {
        if (!result.success) throw new Error(result.error || '发布未完成');
        addToast({ type: 'action', title: '发布已确认', message: result.platform_url || '已收到平台回执' });
        socialAPI.getCalendar().then(setPosts);
      })
      .catch((err) => {
        addToast({ type: 'alert', title: '内容未发布', message: err instanceof Error ? err.message : '发布能力尚未接入，请在平台人工处理' });
        socialAPI.getCalendar().then(setPosts);
      });
  };

  const getPlatformIcon = (platform: string) => {
    switch (platform) {
      case 'tiktok': return '🎵';
      case 'instagram': return '📷';
      case 'facebook': return '📘';
      case 'twitter': return '🐦';
      case 'youtube': return '▶️';
      case 'pinterest': return '📌';
      default: return '📱';
    }
  };

  const getPlatformLabel = (platform: string) => {
    switch (platform) {
      case 'tiktok': return 'TikTok';
      case 'instagram': return 'Instagram';
      case 'facebook': return 'Facebook';
      case 'twitter': return 'Twitter';
      case 'youtube': return 'YouTube';
      case 'pinterest': return 'Pinterest';
      default: return platform;
    }
  };

  const getPostStatusLabel = (status: string) => {
    switch (status) {
      case 'draft': return '草稿';
      case 'scheduled': return '待发布';
      case 'published': return '已发布';
      case 'unverified': return '历史演示 · 未核验';
      case 'failed': return '未发布';
      case 'failed': return '发布失败';
      default: return status;
    }
  };

  const getPostStatusColor = (status: string) => {
    switch (status) {
      case 'draft': return 'bg-neutral-500/15 text-neutral-400';
      case 'scheduled': return 'bg-info-500/15 text-info-400';
      case 'published': return 'bg-success-500/15 text-success-500';
      case 'failed': return 'bg-danger-500/15 text-danger-400';
      default: return 'bg-neutral-500/15 text-neutral-400';
    }
  };

  const tabs = [
    { key: 'accounts' as const, label: '账号管理', icon: Share2 },
    { key: 'posts' as const, label: '发布内容', icon: Send },
    { key: 'calendar' as const, label: '发布日历', icon: Calendar },
    { key: 'performance' as const, label: '数据表现', icon: BarChart3 },
  ];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="text-neutral-500 animate-pulse">加载中...</div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard title="社交账号" value={totalAccounts} icon={Share2} color="text-brand-400" bgColor="bg-brand-500/15" />
        <StatCard title="已发布" value={publishedPosts} icon={Send} color="text-success-500" bgColor="bg-success-500/15" />
        <StatCard title="待发布" value={scheduledPosts} icon={Clock} color="text-info-400" bgColor="bg-info-500/15" />
        <StatCard title="日程安排" value={calendarCount} icon={Calendar} color="text-warning-400" bgColor="bg-warning-500/15" />
      </div>

      <div className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800">
        <div className="p-4 border-b border-neutral-800 flex items-center gap-1">
          {tabs.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${activeTab === tab.key ? 'bg-brand-500/15 text-brand-400' : 'text-neutral-400 hover:text-neutral-200 hover:bg-neutral-800'}`}
            >
              <tab.icon size={14} />
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === 'accounts' && (
          <div>
            <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <Share2 size={16} className="text-brand-400" />
                已连接账号
              </h3>
              <button onClick={() => setShowAddAccount(!showAddAccount)} className="flex items-center gap-1 px-3 py-1.5 bg-brand-500/15 text-brand-400 text-xs font-medium rounded-lg hover:bg-brand-500/20 transition-colors">
                <Plus size={14} /> 添加账号
              </button>
            </div>

            {showAddAccount && (
              <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="p-4 border-b border-neutral-800 bg-neutral-800/50 space-y-2">
                <div className="grid grid-cols-3 gap-2">
                  <select value={newAccount.platform} onChange={(e) => setNewAccount({ ...newAccount, platform: e.target.value })} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
                    <option value="tiktok">TikTok</option>
                    <option value="instagram">Instagram</option>
                    <option value="facebook">Facebook</option>
                    <option value="twitter">Twitter</option>
                    <option value="youtube">YouTube</option>
                    <option value="pinterest">Pinterest</option>
                  </select>
                  <input type="text" value={newAccount.account_name} onChange={(e) => setNewAccount({ ...newAccount, account_name: e.target.value })} placeholder="账号名称" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                  <input type="text" value={newAccount.access_token} onChange={(e) => setNewAccount({ ...newAccount, access_token: e.target.value })} placeholder="Access Token" className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                </div>
                <div className="flex justify-end gap-2">
                  <button onClick={() => setShowAddAccount(false)} className="px-4 py-2 text-sm text-neutral-300 hover:text-neutral-200 transition-colors">取消</button>
                  <button onClick={handleAddAccount} className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">添加</button>
                </div>
              </motion.div>
            )}

            {accounts.length === 0 ? (
              <div className="p-8 text-center">
                <Share2 size={32} className="mx-auto text-neutral-600 mb-2" />
                <p className="text-sm text-neutral-500">暂无社交账号</p>
                <p className="text-xs text-neutral-600 mt-1">添加第一个社交账号开始发布内容</p>
              </div>
            ) : (
              <div className="divide-y divide-neutral-800">
                {accounts.map((account) => (
                  <div key={account.id} className="p-4 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                    <div className="flex items-center gap-3">
                      <span className="text-xl">{getPlatformIcon(account.platform)}</span>
                      <div>
                        <p className="text-sm font-medium text-neutral-100">{account.account_name}</p>
                        <p className="text-xs text-neutral-400">{getPlatformLabel(account.platform)}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      {account.last_published_at && (
                        <p className="text-xs text-neutral-500">最后发布: {new Date(account.last_published_at).toLocaleDateString()}</p>
                      )}
                      <span className={`px-2 py-0.5 text-xs font-medium rounded-full ${account.enabled ? 'bg-success-500/15 text-success-500' : 'bg-neutral-500/15 text-neutral-400'}`}>
                        {account.enabled ? '已启用' : '已禁用'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'posts' && (
          <div>
            <div className="p-4 border-b border-neutral-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <Send size={16} className="text-brand-400" />
                内容列表
              </h3>
              <button onClick={() => setShowCreatePost(!showCreatePost)} className="flex items-center gap-1 px-3 py-1.5 bg-brand-500/15 text-brand-400 text-xs font-medium rounded-lg hover:bg-brand-500/20 transition-colors">
                <Plus size={14} /> 创建帖子
              </button>
            </div>

            {showCreatePost && (
              <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="p-4 border-b border-neutral-800 bg-neutral-800/50 space-y-2">
                <div className="grid grid-cols-2 gap-2">
                  <select value={newPost.account_id} onChange={(e) => setNewPost({ ...newPost, account_id: parseInt(e.target.value) })} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
                    {accounts.map((acc) => (
                      <option key={acc.id} value={acc.id}>{getPlatformIcon(acc.platform)} {acc.account_name}</option>
                    ))}
                  </select>
                  <select value={newPost.content_type} onChange={(e) => setNewPost({ ...newPost, content_type: e.target.value })} className="px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 bg-neutral-900 text-neutral-200">
                    <option value="post">帖子</option>
                    <option value="story">故事</option>
                    <option value="reel">Reel</option>
                    <option value="video">视频</option>
                    <option value="carousel">轮播图</option>
                  </select>
                </div>
                <input type="text" value={newPost.title} onChange={(e) => setNewPost({ ...newPost, title: e.target.value })} placeholder="标题（可选）" className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                <textarea value={newPost.body} onChange={(e) => setNewPost({ ...newPost, body: e.target.value })} placeholder="内容正文" rows={3} className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 resize-none" />
                <input type="text" value={newPost.hashtags} onChange={(e) => setNewPost({ ...newPost, hashtags: e.target.value })} placeholder="标签（逗号分隔，如：跨境电商,好物推荐）" className="w-full px-3 py-2 text-sm border border-neutral-800 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30" />
                <div className="flex justify-end gap-2">
                  <button onClick={() => setShowCreatePost(false)} className="px-4 py-2 text-sm text-neutral-300 hover:text-neutral-200 transition-colors">取消</button>
                  <button onClick={handleCreatePost} className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors">创建</button>
                </div>
              </motion.div>
            )}

            {posts.length === 0 ? (
              <div className="p-8 text-center">
                <Send size={32} className="mx-auto text-neutral-600 mb-2" />
                <p className="text-sm text-neutral-500">暂无帖子</p>
                <p className="text-xs text-neutral-600 mt-1">创建第一个帖子开始发布内容</p>
              </div>
            ) : (
              <div className="divide-y divide-neutral-800">
                {posts.map((post) => (
                  <div key={post.id} className="p-4 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-neutral-100 truncate">{post.title || post.body.slice(0, 50)}</p>
                      <p className="text-xs text-neutral-400 mt-0.5">{post.content_type} · 账号 #{post.account_id}</p>
                    </div>
                    <div className="flex items-center gap-3 ml-4">
                      <span className={`px-2 py-0.5 text-xs font-medium rounded-full ${getPostStatusColor(post.status)}`}>
                        {getPostStatusLabel(post.status)}
                      </span>
                      {post.status === 'draft' && (
                        <button
                          onClick={() => handlePublish(post.id)}
                          className="flex items-center gap-1 px-2 py-1 bg-success-500/15 text-success-500 text-xs font-medium rounded-lg hover:bg-success-500/20 transition-colors"
                        >
                          <Send size={12} /> 发布
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'calendar' && (
          <div>
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <Calendar size={16} className="text-brand-400" />
                发布日历
              </h3>
            </div>
            {calendar.length === 0 ? (
              <div className="p-8 text-center">
                <Calendar size={32} className="mx-auto text-neutral-600 mb-2" />
                <p className="text-sm text-neutral-500">暂无日程安排</p>
                <p className="text-xs text-neutral-600 mt-1">创建帖子并设置发布时间</p>
              </div>
            ) : (
              <div className="divide-y divide-neutral-800">
                {(() => {
                  const grouped: Record<string, any[]> = {};
                  calendar.forEach((item: any) => {
                    const date = item.scheduled_at ? new Date(item.scheduled_at).toLocaleDateString() : '未定';
                    if (!grouped[date]) grouped[date] = [];
                    grouped[date].push(item);
                  });
                  return Object.entries(grouped).map(([date, items]) => (
                    <div key={date}>
                      <div className="px-4 py-2 bg-neutral-800/50">
                        <p className="text-xs font-medium text-neutral-300 flex items-center gap-1.5">
                          <Clock size={12} className="text-info-400" />
                          {date}
                        </p>
                      </div>
                      {items.map((item: any, i: number) => (
                        <div key={i} className="px-4 py-3 flex items-center justify-between hover:bg-neutral-800 transition-colors">
                          <div>
                            <p className="text-sm text-neutral-200">{item.title || item.body?.slice(0, 40) || '未命名帖子'}</p>
                            <p className="text-xs text-neutral-500 mt-0.5">
                              {item.platform && `${getPlatformLabel(item.platform)} · `}
                              {item.scheduled_at ? new Date(item.scheduled_at).toLocaleTimeString() : ''}
                            </p>
                          </div>
                          <span className={`px-2 py-0.5 text-xs font-medium rounded-full ${getPostStatusColor(item.status || 'scheduled')}`}>
                            {getPostStatusLabel(item.status || 'scheduled')}
                          </span>
                        </div>
                      ))}
                    </div>
                  ));
                })()}
              </div>
            )}
          </div>
        )}

        {activeTab === 'performance' && (
          <div>
            <div className="p-4 border-b border-neutral-800">
              <h3 className="text-sm font-semibold text-neutral-200 flex items-center gap-2">
                <BarChart3 size={16} className="text-brand-400" />
                数据表现
              </h3>
            </div>
            {performance ? (
              <div className="p-4 space-y-4">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <div className="p-3 bg-neutral-800/50 rounded-lg">
                    <p className="text-xs text-neutral-400">总展示量</p>
                    <p className="text-lg font-bold text-neutral-100 mt-1">{performance.total_impressions || 0}</p>
                  </div>
                  <div className="p-3 bg-neutral-800/50 rounded-lg">
                    <p className="text-xs text-neutral-400">总互动量</p>
                    <p className="text-lg font-bold text-neutral-100 mt-1">{performance.total_engagements || 0}</p>
                  </div>
                  <div className="p-3 bg-neutral-800/50 rounded-lg">
                    <p className="text-xs text-neutral-400">互动率</p>
                    <p className="text-lg font-bold text-neutral-100 mt-1">{performance.engagement_rate ? `${(performance.engagement_rate * 100).toFixed(1)}%` : '0.0%'}</p>
                  </div>
                  <div className="p-3 bg-neutral-800/50 rounded-lg">
                    <p className="text-xs text-neutral-400">粉丝增长</p>
                    <p className="text-lg font-bold text-neutral-100 mt-1">{performance.follower_growth || 0}</p>
                  </div>
                </div>
                {performance.by_platform && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold text-neutral-300">各平台表现</h4>
                    {Object.entries(performance.by_platform).map(([platform, data]: [string, any]) => (
                      <div key={platform} className="p-3 bg-neutral-800/50 rounded-lg flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span className="text-lg">{getPlatformIcon(platform)}</span>
                          <span className="text-sm text-neutral-200">{getPlatformLabel(platform)}</span>
                        </div>
                        <div className="flex items-center gap-4 text-xs">
                          <span className="text-neutral-400">展示 {data.impressions || 0}</span>
                          <span className="text-neutral-400">互动 {data.engagements || 0}</span>
                          <span className="text-neutral-200 font-medium">互动率 {data.engagement_rate ? `${(data.engagement_rate * 100).toFixed(1)}%` : '0.0%'}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="p-8 text-center">
                <BarChart3 size={32} className="mx-auto text-neutral-600 mb-2" />
                <p className="text-sm text-neutral-500">暂无数据</p>
                <p className="text-xs text-neutral-600 mt-1">发布内容后即可查看数据表现</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
