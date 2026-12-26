import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';

function load(fetch, options = {}) {
  const source = readFileSync(new URL('../src/services/stream.ts', import.meta.url), 'utf8')
    .replace('import.meta.env.VITE_API_BASE_URL', 'undefined');
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022 } }).outputText;
  const scope = { exports: {}, fetch, AbortSignal, TextDecoder, localStorage: { getItem: () => null },
    crypto: { randomUUID: () => 'stable-request-key' }, setTimeout: (fn) => queueMicrotask(fn), ...options };
  vm.runInNewContext(code, scope);
  return scope.exports.streamChat;
}

function events(...chunks) {
  return new Response(new ReadableStream({ start(controller) {
    chunks.forEach((chunk) => controller.enqueue(new TextEncoder().encode(chunk)));
    controller.close();
  } }));
}

function callbacks() {
  const state = { chunks: [], done: [], errors: [], runs: [] };
  return { state, onChunk: (text) => state.chunks.push(text), onThinking: () => {}, onIntent: () => {},
    onRun: (id) => state.runs.push(id), onDone: (text) => state.done.push(text), onError: (text) => state.errors.push(text) };
}

test('lost acknowledgement retries with the same idempotency key', async () => {
  const bodies = [];
  const stream = load(async (_url, init) => {
    if (init.method === 'POST') {
      bodies.push(JSON.parse(init.body));
      if (bodies.length === 1) throw new Error('ack lost');
      return Response.json({ data: { id: 'run-1' } });
    }
    return events('data: {"seq":1,"type":"done","full_text":"完成"}\n\n');
  });
  const cb = callbacks();
  await stream('查询', cb);
  assert.equal(bodies.length, 2);
  assert.equal(bodies[0].idempotency_key, bodies[1].idempotency_key);
  assert.deepEqual(cb.state.runs, ['run-1']);
  assert.deepEqual(cb.state.done, ['完成']);
});

test('reconnect resumes after the cursor and ignores duplicate events', async () => {
  const urls = [];
  const stream = load(async (url, init) => {
    if (init.method === 'POST') return Response.json({ data: { id: 'run-2' } });
    urls.push(url);
    if (urls.length === 1) return events('data: {"seq":1,"type":"content","content":"库存"}\n\n');
    return events('data: {"seq":1,"type":"content","content":"库存"}\r\n\r',
      '\ndata: {"seq":2,"type":"done","full_text":"库存已核对"}\n\n');
  });
  const cb = callbacks();
  await stream('查询', cb);
  assert.ok(urls[1].endsWith('after=1'));
  assert.deepEqual(cb.state.chunks, ['库存']);
  assert.deepEqual(cb.state.done, ['库存已核对']);
  assert.deepEqual(cb.state.errors, []);
});

test('stopping during acknowledgement still exposes the task id without subscribing', async () => {
  const controller = new AbortController();
  const calls = [];
  const stream = load(async (url) => {
    calls.push(url);
    controller.abort();
    return Response.json({ data: { id: 'run-stop' } });
  });
  const cb = callbacks();
  await stream('查询', cb, controller.signal);
  assert.equal(calls.length, 1);
  assert.deepEqual(cb.state.runs, ['run-stop']);
  assert.deepEqual(cb.state.errors, []);
});
