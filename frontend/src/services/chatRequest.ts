export type CancelState = 'idle' | 'waiting_id' | 'submitting' | 'requested' | 'failed' | 'finished';
export interface CancelReceipt { status: string; cancel_requested: boolean }
const terminal = new Set(['completed', 'cancelled', 'failed', 'verification_required']);

/** Each prompt owns its ID and cancellation lifecycle, including a late ACK. */
export class ChatRequest {
  readonly subscription = new AbortController();
  runId = '';
  state: CancelState = 'idle';
  private stopRequested = false;
  private ended = false;
  private pending = false;
  private cancel: (id: string) => Promise<CancelReceipt>;
  private notify: (state: CancelState, error?: unknown, receipt?: CancelReceipt) => void;
  constructor(cancel: (id: string) => Promise<CancelReceipt>,
    notify: (state: CancelState, error?: unknown, receipt?: CancelReceipt) => void) {
    this.cancel = cancel; this.notify = notify;
  }
  acknowledge(id: string) {
    this.runId = id;
    if (this.stopRequested && !this.ended) void this.stop();
  }
  private update(state: CancelState, error?: unknown, receipt?: CancelReceipt) {
    this.state = state; this.notify(state, error, receipt);
  }
  async stop() {
    if (this.ended || this.pending || this.state === 'requested') return;
    this.stopRequested = true;
    if (!this.runId) { this.update('waiting_id'); return; }
    this.pending = true; this.update('submitting');
    try {
      const receipt = await this.cancel(this.runId);
      if (this.ended) return;
      if (terminal.has(receipt.status)) {
        this.ended = true;
        this.update('finished', undefined, receipt);
        this.subscription.abort();
      } else if (receipt.cancel_requested) this.update('requested', undefined, receipt);
      else this.update('failed', new Error('执行端尚未确认取消，请重试或查看任务详情'));
    } catch (e) { if (!this.ended) this.update('failed', e); }
    finally { this.pending = false; }
  }
  finish() { this.ended = true; this.state = 'finished'; }
  disconnect() { this.finish(); this.subscription.abort(); }
}
