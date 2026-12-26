import api from './api';
import type { CustomerSession, CustomerMessage, CustomerTicket, CustomerServiceStats } from '../types';

export interface Evidence { id: string; title: string; kind: string; content: string; source: string; version?: string; freshness?: string }
export interface CustomerDraft {
  run_id: string; session_id: string; language: string; reply_original: string; reply_zh: string;
  context_version: string; evidence: Evidence[]; evidence_ids: string[]; missing_fields: string[];
  risk_level: string; next_actions: string[]; policy_conflicts: string[];
}
export interface Policy {
  id: string; topic: string; title: string; content: string; platform: string; market: string;
  language: string; version: string; source: string; effective_from: string; effective_until: string | null; status: string;
}
export const assistAPI = {
  overview: async (signal: AbortSignal) => {
    const [sessions, tickets, stats, policies] = await Promise.all([
      api.get<CustomerSession[]>('/customer-service/sessions', { signal }),
      api.get<CustomerTicket[]>('/customer-service/tickets', { signal }),
      api.get<CustomerServiceStats>('/customer-service/stats', { signal }),
      api.get<Policy[]>('/customer-service/policies', { signal }),
    ]);
    return { sessions: sessions.data, tickets: tickets.data, stats: stats.data, policies: policies.data };
  },
  messages: async (id: string, signal: AbortSignal) =>
    (await api.get<CustomerMessage[]>(`/customer-service/sessions/${id}/messages`, { signal })).data,
  createSession: async (params: { name: string; email: string; platform: string; market: string; customer_id: string }) =>
    (await api.post<{ session_id: string }>('/customer-service/sessions', null, { params })).data,
  createDraft: async (id: string, key: string) =>
    (await api.post<{ run_id: string }>(`/customer-service/sessions/${id}/ai-reply`, { idempotency_key: key })).data,
  draft: async (id: string, run: string, signal?: AbortSignal) =>
    (await api.get<CustomerDraft>(`/customer-service/sessions/${id}/suggestions/${run}`, { signal })).data,
  feedback: async (id: string, run: string, kind: string, edited_reply = '', reason = '') =>
    (await api.post(`/customer-service/sessions/${id}/suggestions/${run}/feedback`, { kind, edited_reply, reason })).data,
  bindOrder: async (id: string, order_id: string, customer_id: string) =>
    (await api.post(`/customer-service/sessions/${id}/order`, { order_id, customer_id, identity_verified: true })).data,
  handoff: async (id: string, run: string, assigned_to: string, subject: string) =>
    (await api.post(`/customer-service/sessions/${id}/suggestions/${run}/handoff`, { assigned_to, subject })).data,
  resolve: async (id: string) => (await api.post(`/customer-service/tickets/${id}/resolve`)).data,
  addPolicy: async (body: Omit<Policy, 'id' | 'status'>) => (await api.post<Policy>('/customer-service/policies', body)).data,
  retirePolicy: async (id: string) => (await api.post(`/customer-service/policies/${id}/retire`)).data,
};

export interface UnitInput {
  currency: string; net_revenue: number; purchase_cost: number | null; packaging_cost: number | null;
  inbound_shipping: number | null; duties: number | null; platform_fee_rate: number | null;
  fulfillment_cost: number | null; storage_cost: number | null; advertising_cost: number | null;
  after_sales_loss: number | null; payment_cost: number | null; target_margin: number;
  initial_quantity: number; fixed_launch_cost: number; cash_buffer: number; source: string; observed_at: string; estimated: boolean;
}
export interface Economics {
  currency: string; complete: boolean; missing_fields: string[]; contribution_profit: number | null;
  contribution_margin: number | null; total_variable_cost?: number; initial_cash_required?: number;
  break_even_roas?: number | null; target_roas?: number | null; warnings?: string[];
  scenarios: Array<{ name: string; net_revenue: number; total_variable_cost: number; contribution_profit: number; contribution_margin: number }>;
}
export interface MarketEvidence { source: string; observed_at: string; description: string; score: number | null; estimated: boolean }
export interface Candidate {
  id: string; name: string; platform: string; market: string; category: string; source: string; product_url: string;
  supplier: string; moq: number | null; lead_time_days: number | null; compliance_confirmed: boolean | null;
  logistics_compatible: boolean | null; demand: MarketEvidence | null; competition: MarketEvidence | null;
  differentiation: MarketEvidence | null; economics: UnitInput | null; created_at: string; updated_at: string;
}
export type CandidateInput = Omit<Candidate, 'id' | 'created_at' | 'updated_at'>;
export interface SelectionConstraints { platform: string; market: string; currency: string; budget: number; max_moq: number; max_lead_time_days: number; min_margin: number }
export interface SelectionItem {
  candidate_id: string; name: string; category: string; status: string; score: number | null; missing_fields: string[];
  elimination_reasons: string[]; economics: Economics | null; context_version: string; next_step: string;
  evidence_snapshot: { candidate: Candidate; constraints: SelectionConstraints }; score_basis: string;
}
export interface SelectionResult { items: SelectionItem[]; constraints: SelectionConstraints; observed_at: string; rule_version: string }
export interface TrialPlan { context_version: string; constraints: SelectionConstraints; responsible_person: string; quantity: number;
  max_cash: number; advertising_budget: number; observation_days: number; stop_rule: string; target_margin: number; max_return_rate: number }
export interface Trial { id: string; candidate_id: string; status: string; plan: TrialPlan; created_at: string }
export const selectionAPI = {
  candidates: async (signal?: AbortSignal) => (await api.get<Candidate[]>('/product-analysis/candidates', { signal })).data,
  saveCandidate: async (body: CandidateInput, id?: string) =>
    (id ? await api.put<Candidate>(`/product-analysis/candidates/${id}`, body) : await api.post<Candidate>('/product-analysis/candidates', body)).data,
  importCsv: async (csv_text: string) => (await api.post<{ imported: number }>('/product-analysis/candidates/import', { csv_text })).data,
  calculate: async (body: UnitInput) => (await api.post<Economics>('/product-analysis/unit-economics', body)).data,
  analyze: async (candidate_ids: string[], constraints: SelectionConstraints, key: string) =>
    (await api.post<{ run_id: string }>('/product-analysis/selection', { candidate_ids, constraints, idempotency_key: key })).data,
  createTrial: async (id: string, body: TrialPlan) => (await api.post<Trial>(`/product-analysis/candidates/${id}/trial`, body)).data,
  trials: async (signal?: AbortSignal) => (await api.get<Trial[]>('/product-analysis/trials', { signal })).data,
};
