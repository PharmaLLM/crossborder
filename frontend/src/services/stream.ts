const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api';

export interface AgentActionPayload {
  type: string;
  params?: Record<string, unknown>;
  description?: string;
  requires_confirmation?: boolean;
}

export interface StreamEvent {
  type: 'thinking' | 'progress' | 'run' | 'intent' | 'routing' | 'content' | 'tools_used' | 'suggestions' | 'actions' | 'data_card' | 'work' | 'done' | 'error' | 'cancelled' | 'waiting_approval';
  seq?: number;
  run_id?: string;
  content?: string;
  memory_boosted?: boolean;
  intent?: string;
  confidence?: number;
  target?: string;
  tools?: Array<{ tool: string; result: unknown }>;
  round?: number;
  suggestions?: string[];
  full_text?: string;
  actions?: AgentActionPayload[];
  data?: unknown;
  work?: { id: string; status: string };
}

export async function streamChat(
  content: string,
  callbacks: {
    onChunk: (chunk: string) => void;
    onThinking: (msg: string) => void;
    onIntent: (intent: string, confidence: number) => void;
    onRouting?: (target: string, intent: string, extra?: { memory_boosted?: boolean }) => void;
    onToolsUsed?: (tools: Array<{ tool: string; result: unknown }>, round: number) => void;
    onSuggestions?: (suggestions: string[]) => void;
    onActions?: (actions: AgentActionPayload[]) => void;
    onDataCard?: (data: unknown) => void;
    onDone: (fullText: string) => void;
    onError: (error: string) => void;
    onWork?: (work: { id: string; status: string }) => void;
    onRun?: (runId: string) => void;
  },
  signal?: AbortSignal,
  options: { sessionId?: string; userId?: string; context?: Record<string, unknown> } = {},
): Promise<void> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  const token = localStorage.getItem('auth_token');
  if (token) headers.Authorization = `Bearer ${token}`;
  const requestKey = crypto.randomUUID();
  let runId = '';
  let cursor = 0;
  let finished = false;

  const dispatch = (event: StreamEvent) => {
    if (event.seq && event.seq <= cursor) return;
    if (event.seq) cursor = event.seq;
    switch (event.type) {
      case 'progress': case 'thinking': callbacks.onThinking(event.content || '正在执行任务'); break;
      case 'intent': callbacks.onIntent(event.intent || '', event.confidence || 0); break;
      case 'routing': callbacks.onRouting?.(event.target || '', event.intent || '', { memory_boosted: !!event.memory_boosted }); break;
      case 'content': callbacks.onChunk(event.content || ''); break;
      case 'tools_used': callbacks.onToolsUsed?.(event.tools || [], event.round || 0); break;
      case 'actions': callbacks.onActions?.(event.actions || []); break;
      case 'data_card': callbacks.onDataCard?.(event.data); break;
      case 'work': if (event.work) callbacks.onWork?.(event.work); break;
      case 'suggestions': callbacks.onSuggestions?.(event.suggestions || []); break;
      case 'done': finished = true; callbacks.onDone(event.full_text || ''); break;
      case 'error': finished = true; callbacks.onError(event.content || '任务执行失败'); break;
      case 'cancelled': finished = true; callbacks.onDone('任务已取消，已发出的操作请在任务记录中核验。'); break;
      case 'waiting_approval': finished = true; callbacks.onDone('任务正在等待审批，请前往执行页查看。'); break;
    }
  };

  const readEvents = async (response: Response) => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const reader = response.body?.getReader();
    if (!reader) throw new Error('响应缺少事件流');
    const decoder = new TextDecoder();
    let buffer = '';
    try {
      while (!signal?.aborted && !finished) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        buffer = buffer.replace(/\r\n/g, '\n');
        let split;
        while ((split = buffer.indexOf('\n\n')) >= 0) {
          const block = buffer.slice(0, split);
          buffer = buffer.slice(split + 2);
          const data = block.split('\n').filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trimStart()).join('\n');
          if (data) dispatch(JSON.parse(data) as StreamEvent);
        }
      }
    } finally { await reader.cancel().catch(() => {}); }
  };

  try {
    // A task acknowledgement is independent of the event subscription. Retrying uses the same key.
    for (let attempt = 0; attempt < 3 && !runId; attempt++) {
      try {
        const response = await fetch(`${API_BASE}/runs`, {
          method: 'POST', headers, signal: AbortSignal.timeout(15_000),
          body: JSON.stringify({ prompt: content, session_id: options.sessionId || 'default',
            context: options.context || {}, idempotency_key: requestKey }),
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const result = await response.json() as { data: { id: string } };
        runId = result.data.id;
        callbacks.onRun?.(runId);
      } catch (error) { if (attempt === 2) throw error; }
    }
    if (signal?.aborted) return;
    for (let attempt = 0; attempt < 4 && !finished && !signal?.aborted; attempt++) {
      try {
        const response = await fetch(`${API_BASE}/runs/${runId}/events?after=${cursor}`, { headers, signal });
        await readEvents(response);
        if (!finished && !signal?.aborted) throw new Error('连接已中断');
      } catch (error) {
        if (signal?.aborted) return;
        if (attempt === 3) throw error;
        await new Promise((resolve) => setTimeout(resolve, 500 * (attempt + 1)));
      }
    }
  } catch (error) {
    if (!signal?.aborted) callbacks.onError(`${String(error)}。任务可在执行页继续查看。`);
  }
}
