import api from './api';
import type { CustomerDraft, SelectionResult } from './assist';

export interface Recommendation {
  product_id: string; product_name: string; warehouse: string; quantity: number;
  expected_quantity: number; in_transit: number; estimated_cost: number | null; basis: string;
  evidence: { observed_at: string; window_days: number; order_count: number; units_sold: number };
}
export interface AgentRun {
  id: string; prompt: string; mode: string; status: string; cancel_requested: boolean;
  created_at: number; updated_at: number; error: string; context: Record<string, unknown>;
  result: { summary?: string; response?: string; items?: Recommendation[]; proposal?: { items: Recommendation[] };
    orders?: Array<{ order_id: string; verified: boolean; cost_unknown?: boolean }>;
    actions?: unknown[]; data?: unknown; suggestions?: string[];
    draft?: CustomerDraft; selection?: SelectionResult;
    usage?: { model_calls: number; tool_calls: number; estimated_tokens?: number }; provenance?: unknown };
  checkpoint: { proposal?: { items: Recommendation[] }; orders?: Array<{ order_id: string; verified: boolean; cost_unknown?: boolean }> };
}
export interface RunEvent { seq: number; type: string; created_at: number; content?: string; full_text?: string; [key: string]: unknown }
export interface Artifact { id: string; kind: string; created_at: number }
export interface InboxItem { id: string; source: 'task' | 'approval' | 'workflow'; title: string; status: string; created_at: number; detail?: string; href: string }
export interface Inbox { data: InboxItem[]; total: number; errors: string[]; truncated: boolean }
export const runLabels: Record<string, string> = { queued: '等待执行', pending: '等待执行', running: '执行中', waiting_approval: '待审批',
  completed: '已完成', failed: '失败', cancelled: '已取消', verification_required: '待核验', paused: '已暂停' };
export function errorText(error: unknown): string {
  const value = error as { response?: { data?: { detail?: unknown; error?: unknown } }; message?: string };
  const detail = value?.response?.data?.detail ?? value?.response?.data?.error;
  return typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : value?.message || '请求失败，请重试';
}
export const runsAPI = {
  list: async (params: { limit?: number; offset?: number; status?: string; search?: string; session_id?: string; mode?: string }, signal?: AbortSignal) =>
    (await api.get<{ data: AgentRun[]; total: number }>('/runs', { params, signal })).data,
  get: async (id: string, signal?: AbortSignal) => (await api.get<{ data: AgentRun }>(`/runs/${id}`, { signal })).data.data,
  act: async (id: string, action: 'approve' | 'reject' | 'cancel') =>
    (await api.post<{ data: AgentRun }>(`/runs/${id}/${action === 'reject' ? 'approve' : action}`,
      action === 'cancel' ? {} : { approved: action === 'approve' })).data.data,
  timeline: async (id: string, after: number, signal?: AbortSignal) =>
    (await api.get<{ data: RunEvent[]; next_cursor: number; has_more: boolean }>(`/runs/${id}/timeline`, { params: { after }, signal })).data,
  artifacts: async (id: string, signal?: AbortSignal) => (await api.get<{ data: Artifact[] }>(`/runs/${id}/artifacts`, { signal })).data.data,
  artifact: async (id: string, artifact: string) => (await api.get<{ data: unknown }>(`/runs/${id}/artifacts/${artifact}`)).data.data,
  inbox: async (signal?: AbortSignal) => (await api.get<Inbox>('/runs/inbox', { signal })).data,
};
