import { Link } from 'react-router-dom';
import { Home, AlertTriangle } from 'lucide-react';

export default function NotFoundPage() {
  return (
    <div className="flex flex-col items-center justify-center h-[calc(100vh-8rem)] gap-6">
      <div className="p-4 rounded-2xl bg-neutral-800/50">
        <AlertTriangle size={48} className="text-warning-400" />
      </div>
      <div className="text-center">
        <h1 className="text-4xl font-bold text-neutral-100 mb-2">404</h1>
        <p className="text-neutral-400 mb-6">页面未找到</p>
        <Link
          to="/dashboard"
          className="inline-flex items-center gap-2 px-4 py-2 bg-brand-500 text-white rounded-xl hover:bg-brand-600 transition-colors"
        >
          <Home size={16} />
          返回首页
        </Link>
      </div>
    </div>
  );
}
