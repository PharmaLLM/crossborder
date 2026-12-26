import { lazy, Suspense, useEffect, useRef, type LazyExoticComponent, type FC } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/layout/Layout';
import ErrorBoundary, { PageErrorBoundary } from './components/ErrorBoundary';
import ToastContainer from './components/ToastContainer';
import { useAppStore } from './store';
import { useInbox } from './store/inbox';
import { wsService } from './services/websocket';

const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const CommentsPage = lazy(() => import('./pages/CommentsPage'));
const ChatPage = lazy(() => import('./pages/ChatPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));
const CustomerServicePage = lazy(() => import('./pages/CustomerServicePage'));
const ContentFactoryPage = lazy(() => import('./pages/ContentFactoryPage'));
const ProductAnalysisPage = lazy(() => import('./pages/ProductAnalysisPage'));
const AdOptimizationPage = lazy(() => import('./pages/AdOptimizationPage'));
const AttributionPage = lazy(() => import('./pages/AttributionPage'));
const SupplyChainPage = lazy(() => import('./pages/SupplyChainPage'));
const InboxPage = lazy(() => import('./pages/InboxPage'));
const RunDetailPage = lazy(() => import('./pages/RunDetailPage'));
const ExecutionPage = lazy(() => import('./pages/ExecutionPage'));
const ReportsPage = lazy(() => import('./pages/ReportsPage'));
const CollaborationPage = lazy(() => import('./pages/CollaborationPage'));
const ApprovalPage = lazy(() => import('./pages/ApprovalPage'));
const KnowledgeBasePage = lazy(() => import('./pages/KnowledgeBasePage'));
const ObservabilityPage = lazy(() => import('./pages/ObservabilityPage'));
const CompetitorMonitorPage = lazy(() => import('./pages/CompetitorMonitorPage'));
const PricingAdvisorPage = lazy(() => import('./pages/PricingAdvisorPage'));
const OrderManagerPage = lazy(() => import('./pages/OrderManagerPage'));
const ComplianceCheckerPage = lazy(() => import('./pages/ComplianceCheckerPage'));
const CommentInsightPage = lazy(() => import('./pages/CommentInsightPage'));
const CustomerIntelligencePage = lazy(() => import('./pages/CustomerIntelligencePage'));
const AfterSalesPage = lazy(() => import('./pages/AfterSalesPage'));
const SEOAdvisorPage = lazy(() => import('./pages/SEOAdvisorPage'));
const ABTestPage = lazy(() => import('./pages/ABTestPage'));
const SocialPublisherPage = lazy(() => import('./pages/SocialPublisherPage'));
const DataAcquisitionPage = lazy(() => import('./pages/DataAcquisitionPage'));
const PlatformHealthPage = lazy(() => import('./pages/PlatformHealthPage'));
const CrossPlatformPage = lazy(() => import('./pages/CrossPlatformPage'));
const RulesPage = lazy(() => import('./pages/RulesPage'));
const SafetyValvesPage = lazy(() => import('./pages/SafetyValvesPage'));
const SchedulerPage = lazy(() => import('./pages/SchedulerPage'));
const OntologyPage = lazy(() => import('./pages/OntologyPage'));
// F8/F10/F11/F15: 新增页面
const FeedbackInsightPage = lazy(() => import('./pages/FeedbackInsightPage'));
const AuditPage = lazy(() => import('./pages/AuditPage'));
const TenantPage = lazy(() => import('./pages/TenantPage'));
const MemoryPage = lazy(() => import('./pages/MemoryPage'));

// v2.1.0 新增页面
const SkillMarketPage = lazy(() => import('./pages/SkillMarketPage'));
const BenchmarkPage = lazy(() => import('./pages/BenchmarkPage'));
const LandingPagePreviewPage = lazy(() => import('./pages/LandingPagePreviewPage'));

const NotFoundPage = lazy(() => import('./pages/NotFoundPage'));

const pageFallback = (
  <div className="flex items-center justify-center h-96">
    <div className="text-neutral-500 animate-pulse">加载中...</div>
  </div>
);

function withErrorBoundary(Component: LazyExoticComponent<FC>) {
  return (
    <PageErrorBoundary>
      <Component />
    </PageErrorBoundary>
  );
}

function AppContent() {
  const setWsConnected = useAppStore((s) => s.setWsConnected);
  const addToast = useAppStore((s) => s.addToast);
  const fetchBadges = useAppStore((s) => s.fetchBadges);
  const fetchAgents = useAppStore((s) => s.fetchAgents);
  const welcomeShownRef = useRef(false);

  useEffect(() => {
    const handleWsConnected = () => setWsConnected(true);
    const handleWsDisconnected = () => setWsConnected(false);
    const handleWsNotification = (payload: Record<string, unknown>) => {
      const data = payload as { title?: string; message?: string };
      addToast({ type: 'reminder', title: data.title || '通知', message: data.message || '' });
    };
    const refreshInbox = () => { if (!document.hidden) void useInbox.getState().refresh(); };
    refreshInbox();
    const inboxTimer = window.setInterval(refreshInbox, 15000);
    document.addEventListener("visibilitychange", refreshInbox);
    const handleWsDataUpdate = () => { void fetchBadges(); refreshInbox(); };

    // F9: 监听后端 notify_comment_new 事件 — 新评论实时推送
    const handleWsCommentNew = (payload: Record<string, unknown>) => {
      const data = payload as { platform?: string; content?: string; sentiment?: string };
      addToast({
        type: 'reminder',
        title: '新评论',
        message: `${data.platform || '未知平台'}: ${(data.content || '').slice(0, 50)}${(data.content || '').length > 50 ? '...' : ''}`,
      });
      // 同时刷新 badges,让待处理评论计数实时更新
      fetchBadges();
    };

    // F7: 统一 API 错误 toast — 监听 api.ts 拦截器派发的事件
    const handleApiError = (event: Event) => {
      const detail = (event as CustomEvent<string>).detail;
      addToast({
        type: 'alert',
        title: '请求失败',
        message: detail || '请稍后重试',
      });
    };
    window.addEventListener('api:error', handleApiError as EventListener);

    wsService.on('connected', handleWsConnected);
    wsService.on('disconnected', handleWsDisconnected);
    wsService.on('notification', handleWsNotification);
    wsService.on('data_update', handleWsDataUpdate);
    wsService.on('comment_new', handleWsCommentNew);

    // 先获取 badges，完成后基于真实数据显示欢迎信息（避免 stale closure）
    fetchBadges().then(() => {
      if (!welcomeShownRef.current && !sessionStorage.getItem('welcome_shown')) {
        welcomeShownRef.current = true;
        const pendingComments = useAppStore.getState().badges.pendingComments;
        if (pendingComments > 0) {
          addToast({
            type: 'reminder',
            title: '欢迎回来',
            message: `CrossBorder 已就绪，今日有 ${pendingComments} 条待处理评论`,
          });
        } else {
          addToast({
            type: 'reminder',
            title: '欢迎回来',
            message: '欢迎使用 CrossBorder 工作台',
          });
        }
        sessionStorage.setItem('welcome_shown', 'true');
      }
    }).catch(() => {
      // fetchBadges 失败时仍显示默认欢迎
      if (!welcomeShownRef.current && !sessionStorage.getItem('welcome_shown')) {
        welcomeShownRef.current = true;
        addToast({ type: 'reminder', title: '欢迎回来', message: '欢迎使用 CrossBorder 工作台' });
        sessionStorage.setItem('welcome_shown', 'true');
      }
    });

    fetchAgents();
    wsService.connect();

    return () => {
      clearInterval(inboxTimer);
      document.removeEventListener("visibilitychange", refreshInbox);
      wsService.off('connected', handleWsConnected);
      wsService.off('disconnected', handleWsDisconnected);
      wsService.off('notification', handleWsNotification);
      wsService.off('data_update', handleWsDataUpdate);
      wsService.off('comment_new', handleWsCommentNew);
      window.removeEventListener('api:error', handleApiError as EventListener);
      wsService.disconnect();
    };
  }, []);

  return (
    <ErrorBoundary>
      <Layout>
        <Suspense fallback={pageFallback}>
          <Routes>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={withErrorBoundary(DashboardPage)} />
            <Route path="/ai-agent" element={withErrorBoundary(ChatPage)} />
            <Route path="/comments" element={withErrorBoundary(CommentsPage)} />
            <Route path="/customer-service" element={withErrorBoundary(CustomerServicePage)} />
            <Route path="/content-factory" element={withErrorBoundary(ContentFactoryPage)} />
            <Route path="/product-analysis" element={withErrorBoundary(ProductAnalysisPage)} />
            <Route path="/ad-optimization" element={withErrorBoundary(AdOptimizationPage)} />
            <Route path="/attribution" element={withErrorBoundary(AttributionPage)} />
            <Route path="/supply-chain" element={withErrorBoundary(SupplyChainPage)} />
            <Route path="/inbox" element={withErrorBoundary(InboxPage)} />
            <Route path="/tasks/:runId" element={withErrorBoundary(RunDetailPage)} />
            <Route path="/execution" element={withErrorBoundary(ExecutionPage)} />
            <Route path="/collaboration" element={withErrorBoundary(CollaborationPage)} />
            <Route path="/approval" element={withErrorBoundary(ApprovalPage)} />
            <Route path="/knowledge-base" element={withErrorBoundary(KnowledgeBasePage)} />
            <Route path="/observability" element={withErrorBoundary(ObservabilityPage)} />
            <Route path="/reports" element={withErrorBoundary(ReportsPage)} />
            <Route path="/competitor-monitor" element={withErrorBoundary(CompetitorMonitorPage)} />
            <Route path="/pricing-advisor" element={withErrorBoundary(PricingAdvisorPage)} />
            <Route path="/order-manager" element={withErrorBoundary(OrderManagerPage)} />
            <Route path="/compliance-checker" element={withErrorBoundary(ComplianceCheckerPage)} />
            <Route path="/comment-insight" element={withErrorBoundary(CommentInsightPage)} />
            <Route path="/customer-intelligence" element={withErrorBoundary(CustomerIntelligencePage)} />
            <Route path="/after-sales" element={withErrorBoundary(AfterSalesPage)} />
            <Route path="/seo-advisor" element={withErrorBoundary(SEOAdvisorPage)} />
            <Route path="/ab-test" element={withErrorBoundary(ABTestPage)} />
            <Route path="/social-publisher" element={withErrorBoundary(SocialPublisherPage)} />
            <Route path="/data-acquisition" element={withErrorBoundary(DataAcquisitionPage)} />
            <Route path="/platform-health" element={withErrorBoundary(PlatformHealthPage)} />
            <Route path="/cross-platform" element={withErrorBoundary(CrossPlatformPage)} />
            <Route path="/rules" element={withErrorBoundary(RulesPage)} />
            <Route path="/safety-valves" element={withErrorBoundary(SafetyValvesPage)} />
            <Route path="/scheduler" element={withErrorBoundary(SchedulerPage)} />
            <Route path="/ontology" element={withErrorBoundary(OntologyPage)} />
          <Route path="/memory" element={withErrorBoundary(MemoryPage)} />
          <Route path="/skill-market" element={withErrorBoundary(SkillMarketPage)} />
          <Route path="/benchmarks" element={withErrorBoundary(BenchmarkPage)} />
          <Route path="/landing-pages" element={withErrorBoundary(LandingPagePreviewPage)} />
          <Route path="/feedback-insight" element={withErrorBoundary(FeedbackInsightPage)} />
          <Route path="/audit" element={withErrorBoundary(AuditPage)} />
          <Route path="/tenant" element={withErrorBoundary(TenantPage)} />
            <Route path="/settings" element={withErrorBoundary(SettingsPage)} />
            <Route path="/chat" element={<Navigate to="/ai-agent" replace />} />
            <Route path="/cs" element={<Navigate to="/customer-service" replace />} />
            <Route path="/content" element={<Navigate to="/content-factory" replace />} />
            <Route path="/selection" element={<Navigate to="/product-analysis" replace />} />
            <Route path="/ads" element={<Navigate to="/ad-optimization" replace />} />
            <Route path="/inventory" element={<Navigate to="/supply-chain" replace />} />
            <Route path="*" element={withErrorBoundary(NotFoundPage)} />
          </Routes>
        </Suspense>
        <ToastContainer />
      </Layout>
    </ErrorBoundary>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppContent />
    </BrowserRouter>
  );
}
