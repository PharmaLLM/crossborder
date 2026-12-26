import { useCallback, useEffect, useRef, useState } from 'react';
import { errorText } from '../services/runs';

/** One request at a time; late results cannot replace a changed route or filter. */
export function usePolling<T>(load: (signal: AbortSignal) => Promise<T>, interval = 15000) {
  const [snapshot, setSnapshot] = useState<{ load: typeof load; data?: T; error: string; updatedAt?: number }>();
  const current = snapshot?.load === load ? snapshot : undefined;
  const refreshRef = useRef<() => Promise<void>>(async () => {});
  useEffect(() => {
    const controller = new AbortController();
    let pending = false;
    const refresh = async () => {
      if (pending || controller.signal.aborted) return;
      pending = true;
      try {
        const data = await load(controller.signal);
        if (!controller.signal.aborted) setSnapshot({ load, data, error: '', updatedAt: Date.now() });
      } catch (e) {
        if (!controller.signal.aborted) setSnapshot(previous => ({
          ...(previous?.load === load ? previous : {}), load, error: errorText(e),
        }));
      } finally { pending = false; }
    };
    refreshRef.current = refresh;
    void refresh();
    const onVisible = () => { if (!document.hidden) void refresh(); };
    const timer = window.setInterval(onVisible, interval);
    document.addEventListener('visibilitychange', onVisible);
    return () => { controller.abort(); clearInterval(timer); document.removeEventListener('visibilitychange', onVisible); };
  }, [load, interval]);
  const refresh = useCallback(() => refreshRef.current(), []);
  return { data: current?.data, error: current?.error || '', loading: !current, updatedAt: current?.updatedAt, refresh };
}
