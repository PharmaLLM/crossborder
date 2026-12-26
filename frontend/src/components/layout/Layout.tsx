import { useEffect, useRef } from 'react';
import { X } from 'lucide-react';
import { useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import Header from './Header';

export default function Layout({ children }: { children: React.ReactNode }) {
  const drawer = useRef<HTMLDialogElement>(null);
  const location = useLocation();
  const close = () => drawer.current?.close();
  useEffect(() => { drawer.current?.close(); }, [location.pathname, location.search]);
  return <div className="flex h-dvh overflow-hidden bg-[#0a0a0a]">
    <Sidebar />
    <dialog ref={drawer} aria-label="业务导航菜单" className="m-0 h-dvh max-h-none w-80 max-w-[90vw] bg-neutral-900 text-neutral-200 border-0 p-0 backdrop:bg-black/60"
      onClick={e => { if (e.target === e.currentTarget) { const rect = e.currentTarget.getBoundingClientRect(); if (e.clientX > rect.right || e.clientY > rect.bottom) close(); } }}>
      <button onClick={close} aria-label="关闭导航菜单" className="absolute right-3 top-5 z-30 p-2 bg-neutral-800 rounded-lg"><X size={20} /></button>
      <Sidebar mobile onNavigate={close} />
    </dialog>
    <div className="flex-1 flex flex-col min-w-0 min-h-0 relative z-10">
      <Header onOpenNav={() => drawer.current?.showModal()} />
      <main className="flex-1 min-h-0 overflow-auto p-4 md:p-6"><div className="max-w-7xl mx-auto">{children}</div></main>
    </div>
  </div>;
}
