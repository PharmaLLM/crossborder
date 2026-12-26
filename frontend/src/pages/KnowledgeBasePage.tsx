import { useState, useEffect, useCallback } from 'react';
import { motion } from 'framer-motion';
import {
  BookOpen, Search, Plus, Trash2, Tag, FileText,
  Filter, Save, X, Eye, Globe, Upload, MessageSquare, Bot, Database, Loader2,
} from 'lucide-react';
import { knowledgeBaseAPI, knowledgeIngestAPI } from '../services/api';
import { useAppStore } from '../store';
import type { KnowledgeDoc, KnowledgeSource } from '../types';

export default function KnowledgeBasePage() {
  const { addToast } = useAppStore();
  const [docs, setDocs] = useState<KnowledgeDoc[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [searchMode, setSearchMode] = useState<'hybrid' | 'vector' | 'bm25'>('hybrid');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [showNew, setShowNew] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newContent, setNewContent] = useState('');
  const [newCategory, setNewCategory] = useState('general');
  const [newTags, setNewTags] = useState('');
  const [selectedDoc, setSelectedDoc] = useState<KnowledgeDoc | null>(null);

  const [showIngest, setShowIngest] = useState(false);
  const [ingestTab, setIngestTab] = useState<'url' | 'file' | 'reviews' | 'chats' | 'sources'>('url');
  const [ingestUrl, setIngestUrl] = useState('');
  const [ingestSelector, setIngestSelector] = useState('');
  const [ingestCategory, setIngestCategory] = useState('general');
  const [ingestFilePath, setIngestFilePath] = useState('');
  const [ingestFileCategory, setIngestFileCategory] = useState('general');
  const [reviewPlatform, setReviewPlatform] = useState('all');
  const [reviewMinRating, setReviewMinRating] = useState(3);
  const [chatMinFrequency, setChatMinFrequency] = useState(3);
  const [sources, setSources] = useState<KnowledgeSource[]>([]);
  const [ingesting, setIngesting] = useState(false);

  const fetchData = useCallback(async () => {
    try {
      const res = await knowledgeBaseAPI.getAll();
      const docs = Array.isArray(res) ? res : res.documents || res.data || [];
      setDocs(docs);
    } catch {
      // silent
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchSources = useCallback(async () => {
    try {
      const res = await knowledgeIngestAPI.listSources();
      setSources(Array.isArray(res) ? res : res.sources || res.data || []);
    } catch {
      // silent
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  useEffect(() => {
    if (showIngest && ingestTab === 'sources') {
      fetchSources();
    }
  }, [showIngest, ingestTab, fetchSources]);

  const handleSearch = async () => {
    if (!search.trim()) {
      fetchData();
      return;
    }
    try {
      const res = await knowledgeBaseAPI.search(search, 5, searchMode);
      // 兼容数组与对象两种响应格式
      const data = Array.isArray(res) ? res : (res.documents || res.data || []);
      setDocs(data);
    } catch {
      // silent
    }
  };

  const handleAdd = async () => {
    if (!newTitle.trim() || !newContent.trim()) return;
    try {
      await knowledgeBaseAPI.add(newTitle, newContent, newCategory, newTags.split(',').map(t => t.trim()).filter(Boolean));
      setNewTitle('');
      setNewContent('');
      setNewCategory('general');
      setNewTags('');
      setShowNew(false);
      fetchData();
    } catch {
      // silent
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await knowledgeBaseAPI.delete(id);
      fetchData();
      if (selectedDoc?.id === id) setSelectedDoc(null);
    } catch {
      // silent
    }
  };

  const handleIngestUrl = async () => {
    if (!ingestUrl.trim()) return;
    setIngesting(true);
    try {
      await knowledgeIngestAPI.ingestUrl(ingestUrl, ingestSelector, ingestCategory);
      addToast({ type: 'action', title: 'URL 导入成功', message: `${ingestUrl} 已导入知识库` });
      setIngestUrl('');
      setIngestSelector('');
      fetchData();
    } catch {
      addToast({ type: 'alert', title: 'URL 导入失败', message: '请检查 URL 是否有效' });
    } finally {
      setIngesting(false);
    }
  };

  const handleIngestFile = async () => {
    if (!ingestFilePath.trim()) return;
    setIngesting(true);
    try {
      await knowledgeIngestAPI.ingestFile(ingestFilePath, ingestFileCategory);
      addToast({ type: 'action', title: '文件导入成功', message: `${ingestFilePath} 已导入知识库` });
      setIngestFilePath('');
      fetchData();
    } catch {
      addToast({ type: 'alert', title: '文件导入失败', message: '请检查文件路径是否有效' });
    } finally {
      setIngesting(false);
    }
  };

  const handleExtractReviews = async () => {
    setIngesting(true);
    try {
      await knowledgeIngestAPI.extractFromReviews(reviewPlatform, reviewMinRating);
      addToast({ type: 'action', title: '评论提取成功', message: `已从 ${reviewPlatform} 提取评论知识` });
      fetchData();
    } catch {
      addToast({ type: 'alert', title: '评论提取失败', message: '请稍后重试' });
    } finally {
      setIngesting(false);
    }
  };

  const handleExtractChats = async () => {
    setIngesting(true);
    try {
      await knowledgeIngestAPI.extractFromChats(chatMinFrequency);
      addToast({ type: 'action', title: 'FAQ 提取成功', message: '已从聊天记录提取 FAQ' });
      fetchData();
    } catch {
      addToast({ type: 'alert', title: 'FAQ 提取失败', message: '请稍后重试' });
    } finally {
      setIngesting(false);
    }
  };

  const categories = [...new Set(docs.map(d => d.category || 'general'))];
  const [showAllCats, setShowAllCats] = useState(false);
  const MAX_VISIBLE_CATS = 5;
  const visibleCategories = showAllCats ? categories : categories.slice(0, MAX_VISIBLE_CATS);
  const hasMoreCats = categories.length > MAX_VISIBLE_CATS;

  const filteredDocs = docs.filter(d => {
    if (selectedCategory && (d.category || 'general') !== selectedCategory) return false;
    return true;
  });

  const ingestTabs = [
    { id: 'url' as const, label: 'URL 导入', icon: Globe },
    { id: 'file' as const, label: '文件导入', icon: Upload },
    { id: 'reviews' as const, label: '评论提取', icon: MessageSquare },
    { id: 'chats' as const, label: '聊天FAQ', icon: Bot },
    { id: 'sources' as const, label: '数据源', icon: Database },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-neutral-100">知识库管理</h1>
          <p className="text-sm text-neutral-400 mt-1">RAG 知识库，为 AI Agent 提供业务上下文与专业知识</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowIngest(!showIngest)}
            className="flex items-center gap-1.5 px-3 py-2 bg-purple-500/15 text-purple-400 text-sm font-medium rounded-lg hover:bg-purple-500/25 transition-colors"
          >
            {showIngest ? <X size={16} /> : <Upload size={16} />}
            {showIngest ? '收起' : '自动导入'}
          </button>
          <button
            onClick={() => setShowNew(!showNew)}
            className="flex items-center gap-1.5 px-3 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors"
          >
            {showNew ? <X size={16} /> : <Plus size={16} />}
            {showNew ? '取消' : '新增文档'}
          </button>
        </div>
      </div>

      {showIngest && (
        <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-5">
          <div className="flex items-center gap-1 mb-4">
            {ingestTabs.map((tab) => {
              const TabIcon = tab.icon;
              return (
                <button
                  key={tab.id}
                  onClick={() => setIngestTab(tab.id)}
                  className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                    ingestTab === tab.id ? 'bg-purple-500/20 text-purple-300' : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'
                  }`}
                >
                  <TabIcon size={12} />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {ingestTab === 'url' && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input
                  type="text"
                  value={ingestUrl}
                  onChange={(e) => setIngestUrl(e.target.value)}
                  placeholder="输入 URL..."
                  className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                />
                <input
                  type="text"
                  value={ingestSelector}
                  onChange={(e) => setIngestSelector(e.target.value)}
                  placeholder="CSS 选择器（可选）..."
                  className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                />
                <div className="flex gap-2">
                  <select
                    value={ingestCategory}
                    onChange={(e) => setIngestCategory(e.target.value)}
                    className="flex-1 px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                  >
                    <option value="general">通用</option>
                    <option value="product">产品知识</option>
                    <option value="policy">政策法规</option>
                    <option value="faq">常见问题</option>
                    <option value="support">客服支持</option>
                  </select>
                  <button
                    onClick={handleIngestUrl}
                    disabled={ingesting}
                    className="px-4 py-2 bg-purple-500 text-white text-sm font-medium rounded-lg hover:bg-purple-600 transition-colors disabled:opacity-50 flex items-center gap-1.5"
                  >
                    {ingesting ? <Loader2 size={14} className="animate-spin" /> : <Globe size={14} />}
                    导入
                  </button>
                </div>
              </div>
            </div>
          )}

          {ingestTab === 'file' && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input
                  type="text"
                  value={ingestFilePath}
                  onChange={(e) => setIngestFilePath(e.target.value)}
                  placeholder="输入文件路径..."
                  className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                />
                <select
                  value={ingestFileCategory}
                  onChange={(e) => setIngestFileCategory(e.target.value)}
                  className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                >
                  <option value="general">通用</option>
                  <option value="product">产品知识</option>
                  <option value="policy">政策法规</option>
                  <option value="faq">常见问题</option>
                  <option value="support">客服支持</option>
                </select>
                <button
                  onClick={handleIngestFile}
                  disabled={ingesting}
                  className="px-4 py-2 bg-purple-500 text-white text-sm font-medium rounded-lg hover:bg-purple-600 transition-colors disabled:opacity-50 flex items-center gap-1.5"
                >
                  {ingesting ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
                  导入
                </button>
              </div>
            </div>
          )}

          {ingestTab === 'reviews' && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <select
                  value={reviewPlatform}
                  onChange={(e) => setReviewPlatform(e.target.value)}
                  className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                >
                  <option value="all">全部平台</option>
                  <option value="amazon">Amazon</option>
                  <option value="shopee">Shopee</option>
                  <option value="tiktok">TikTok</option>
                  <option value="lazada">Lazada</option>
                </select>
                <input
                  type="number"
                  value={reviewMinRating}
                  onChange={(e) => setReviewMinRating(parseInt(e.target.value) || 1)}
                  placeholder="最低评分"
                  min={1}
                  max={5}
                  className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                />
                <button
                  onClick={handleExtractReviews}
                  disabled={ingesting}
                  className="px-4 py-2 bg-purple-500 text-white text-sm font-medium rounded-lg hover:bg-purple-600 transition-colors disabled:opacity-50 flex items-center gap-1.5"
                >
                  {ingesting ? <Loader2 size={14} className="animate-spin" /> : <MessageSquare size={14} />}
                  提取
                </button>
              </div>
            </div>
          )}

          {ingestTab === 'chats' && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input
                  type="number"
                  value={chatMinFrequency}
                  onChange={(e) => setChatMinFrequency(parseInt(e.target.value) || 3)}
                  placeholder="最低频次"
                  min={1}
                  className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500/30"
                />
                <button
                  onClick={handleExtractChats}
                  disabled={ingesting}
                  className="px-4 py-2 bg-purple-500 text-white text-sm font-medium rounded-lg hover:bg-purple-600 transition-colors disabled:opacity-50 flex items-center gap-1.5"
                >
                  {ingesting ? <Loader2 size={14} className="animate-spin" /> : <Bot size={14} />}
                  提取
                </button>
              </div>
            </div>
          )}

          {ingestTab === 'sources' && (
            <div className="space-y-3">
              {sources.length === 0 ? (
                <div className="text-center py-6">
                  <Database size={32} className="text-neutral-500 mx-auto mb-2" />
                  <p className="text-xs text-neutral-500">暂无配置的数据源</p>
                </div>
              ) : (
                <div className="divide-y divide-neutral-800">
                  {sources.map((source) => (
                    <div key={source.id} className="py-3 flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <div className={`w-2 h-2 rounded-full ${source.enabled ? 'bg-success-500' : 'bg-neutral-600'}`} />
                        <div>
                          <p className="text-sm text-neutral-200">{source.name}</p>
                          <p className="text-xs text-neutral-500">{source.source_type} · 导入 {source.ingest_count} 次</p>
                        </div>
                      </div>
                      <span className={`text-xs px-2 py-0.5 rounded-full ${source.enabled ? 'bg-success-500/15 text-success-400' : 'bg-neutral-800 text-neutral-500'}`}>
                        {source.enabled ? '已启用' : '已禁用'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </motion.div>
      )}

      {showNew && (
        <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-5">
          <h3 className="text-sm font-semibold text-neutral-200 mb-3">新增文档</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input
              type="text"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="文档标题..."
              className="px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30"
            />
            <div className="flex gap-2">
              <select
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
                className="flex-1 px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              >
                <option value="general">通用</option>
                <option value="product">产品知识</option>
                <option value="policy">政策法规</option>
                <option value="faq">常见问题</option>
                <option value="support">客服支持</option>
              </select>
            </div>
          </div>
          <textarea
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            placeholder="文档内容..."
            className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 mt-3 min-h-24 resize-y"
          />
          <input
            type="text"
            value={newTags}
            onChange={(e) => setNewTags(e.target.value)}
            placeholder="标签，逗号分隔..."
            className="w-full px-3 py-2 text-sm bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 mt-3"
          />
          <div className="flex justify-end gap-2 mt-3">
            <button
              onClick={handleAdd}
              className="px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-lg hover:bg-brand-600 transition-colors flex items-center gap-1.5"
            >
              <Save size={14} />
              保存
            </button>
          </div>
        </motion.div>
      )}

      <div className="flex items-center gap-3">
        <div className="flex-1 flex gap-2">
          <div className="flex-1 flex items-center gap-2 bg-neutral-800 border border-neutral-700 rounded-lg px-3">
            <Search size={14} className="text-neutral-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="语义搜索知识库..."
              className="flex-1 bg-transparent py-2 text-sm focus:outline-none"
              onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
            />
          </div>
          <select
            value={searchMode}
            onChange={(e) => setSearchMode(e.target.value as 'hybrid' | 'vector' | 'bm25')}
            className="px-3 py-2 text-xs bg-neutral-800 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500/30 text-neutral-300"
          >
            <option value="hybrid">混合检索</option>
            <option value="vector">向量检索</option>
            <option value="bm25">BM25 检索</option>
          </select>
          <button
            onClick={handleSearch}
            className="px-4 py-2 bg-brand-600 text-white text-sm font-medium rounded-lg hover:bg-brand-700 transition-colors"
          >
            搜索
          </button>
        </div>
        <div className="flex items-center gap-1 flex-wrap">
          <Filter size={14} className="text-neutral-500" />
          <button
            onClick={() => setSelectedCategory('')}
            className={`px-2 py-1 text-xs rounded-lg transition-colors ${!selectedCategory ? 'bg-brand-600 text-white' : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'}`}
          >
            全部
          </button>
          {visibleCategories.map((cat) => (
            <button
              key={cat}
              onClick={() => setSelectedCategory(cat === selectedCategory ? '' : cat)}
              className={`px-2 py-1 text-xs rounded-lg transition-colors ${selectedCategory === cat ? 'bg-brand-600 text-white' : 'bg-neutral-800 text-neutral-400 hover:bg-neutral-700'}`}
            >
              {cat}
            </button>
          ))}
          {hasMoreCats && (
            <button
              onClick={() => setShowAllCats(!showAllCats)}
              className="px-2 py-1 text-xs rounded-lg bg-neutral-800 text-neutral-500 hover:text-neutral-300 hover:bg-neutral-700 transition-colors"
            >
              {showAllCats ? '收起' : `+${categories.length - MAX_VISIBLE_CATS}`}
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="h-24 bg-neutral-900/80 rounded-xl border border-neutral-800 animate-pulse" />
          ))}
        </div>
      ) : filteredDocs.length === 0 ? (
        <div className="card-medical p-12 text-center">
          <BookOpen size={48} className="text-neutral-500 mx-auto mb-3" />
          <p className="text-neutral-400">知识库为空，请先添加文档</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="space-y-3">
            {filteredDocs.map((doc) => (
              <motion.div
                key={doc.id}
                initial={{ opacity: 0, y: 5 }}
                animate={{ opacity: 1, y: 0 }}
                onClick={() => setSelectedDoc(doc)}
                className={`p-4 rounded-xl border cursor-pointer transition-all ${
                  selectedDoc?.id === doc.id
                    ? 'border-brand-500/50 bg-brand-500/5'
                    : 'border-neutral-800 hover:border-neutral-700 bg-neutral-900/80'
                }`}
              >
                <div className="flex items-start gap-2">
                  <FileText size={16} className="text-neutral-500 mt-0.5 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-neutral-200 truncate">{doc.title}</p>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="text-xs text-neutral-500">{doc.category || 'general'}</span>
                      {Array.isArray(doc.tags) && doc.tags.length > 0 && (
                        <div className="flex gap-1">
                          {doc.tags.slice(0, 2).map((tag) => (
                            <span key={tag} className="text-[10px] px-1.5 py-0.5 bg-neutral-800 text-neutral-500 rounded">
                              {tag}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </motion.div>
            ))}
          </div>

          <div className="lg:col-span-2 bg-neutral-900/80 backdrop-blur rounded-xl border border-neutral-800 p-5">
            {selectedDoc ? (
              <div>
                <div className="flex items-start justify-between gap-3 mb-4">
                  <div>
                    <h3 className="text-sm font-semibold text-neutral-200">{selectedDoc.title}</h3>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="text-xs text-neutral-500">{selectedDoc.category || 'general'}</span>
                      <span className="text-xs text-neutral-600">·</span>
                      <span className="text-xs text-neutral-500">{new Date(selectedDoc.created_at).toLocaleDateString('zh-CN')}</span>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDelete(selectedDoc.id)}
                    className="p-1.5 text-neutral-500 hover:text-red-400 transition-colors"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
                {Array.isArray(selectedDoc.tags) && selectedDoc.tags.length > 0 && (
                  <div className="flex flex-wrap gap-1 mb-3">
                    {selectedDoc.tags.map((tag) => (
                      <span key={tag} className="flex items-center gap-0.5 text-xs px-2 py-0.5 bg-brand-500/10 text-brand-400 rounded-full">
                        <Tag size={10} />
                        {tag}
                      </span>
                    ))}
                  </div>
                )}
                <div className="p-4 bg-neutral-800/50 rounded-lg">
                  <p className="text-sm text-neutral-300 whitespace-pre-wrap">{selectedDoc.content}</p>
                </div>
              </div>
            ) : (
              <div className="h-full flex items-center justify-center text-neutral-500">
                <div className="text-center">
                  <Eye size={32} className="text-neutral-500 mx-auto mb-2" />
                  <p className="text-xs">选择文档查看详情</p>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
