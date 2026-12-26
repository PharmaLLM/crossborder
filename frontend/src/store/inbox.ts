import { create } from 'zustand';
import { runsAPI, errorText, type Inbox } from '../services/runs';

let inFlight: Promise<void> | undefined;
export const useInbox = create<{ data?: Inbox; error: string; loading: boolean; updatedAt?: number; refresh: () => Promise<void> }>((set) => ({
  error: '', loading: true,
  refresh: () => {
    if (inFlight) return inFlight;
    inFlight = runsAPI.inbox().then(data => set({ data, error: '', loading: false, updatedAt: Date.now() }))
      .catch(e => set({ error: errorText(e), loading: false })).finally(() => { inFlight = undefined; });
    return inFlight;
  },
}));
