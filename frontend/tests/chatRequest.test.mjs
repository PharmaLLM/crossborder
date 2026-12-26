import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';
const code = ts.transpileModule(readFileSync(new URL('../src/services/chatRequest.ts', import.meta.url), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const scope = { exports: {}, AbortController, Set, Error }; vm.runInNewContext(code, scope);
const { ChatRequest } = scope.exports;
const settle = () => new Promise(resolve => setImmediate(resolve));

test('stop before ACK cancels that request once the ID arrives', async () => {
  const calls = [], states = [];
  const request = new ChatRequest(async id => { calls.push(id); return { status: 'cancelled', cancel_requested: true }; }, state => states.push(state));
  await request.stop(); assert.equal(request.state, 'waiting_id'); assert.equal(request.subscription.signal.aborted, false);
  request.acknowledge('old-task'); await settle();
  assert.deepEqual(calls, ['old-task']); assert.equal(request.state, 'finished'); assert.equal(request.subscription.signal.aborted, true);
  assert.deepEqual(states, ['waiting_id', 'submitting', 'finished']);
});
test('cancellation failure stays subscribed and can be retried', async () => {
  let calls = 0;
  const request = new ChatRequest(async () => { if (++calls === 1) throw new Error('network offline'); return { status: 'running', cancel_requested: true }; }, () => {});
  request.acknowledge('run'); await request.stop();
  assert.equal(request.state, 'failed'); assert.equal(request.subscription.signal.aborted, false);
  await request.stop(); assert.equal(request.state, 'requested'); assert.equal(request.subscription.signal.aborted, false);
  await request.stop(); assert.equal(calls, 2);
});
test('late cancellation response cannot overwrite a completed request', async () => {
  let resolve; const notices = [];
  const request = new ChatRequest(() => new Promise(done => { resolve = done; }), (state, _error, receipt) => notices.push([state, receipt]));
  request.acknowledge('completed-run'); const pending = request.stop(); request.finish();
  resolve({ status: 'cancelled', cancel_requested: true }); await pending;
  assert.equal(request.subscription.signal.aborted, false); assert.equal(notices.length, 1);
});
test('overlapping requests retain independent IDs and finish states', async () => {
  const calls = []; let resolve;
  const old = new ChatRequest(id => { calls.push(id); return new Promise(done => { resolve = done; }); }, () => {});
  const next = new ChatRequest(async id => { calls.push(id); return { status: 'cancelled', cancel_requested: true }; }, () => {});
  await old.stop(); old.acknowledge('old'); next.acknowledge('new'); await next.stop();
  resolve({ status: 'running', cancel_requested: true }); await settle();
  assert.deepEqual(calls, ['old', 'new']); assert.equal(old.state, 'requested'); assert.equal(next.state, 'finished');
});
test('unmount disconnects the subscription without cancelling the server task', async () => {
  const calls = [];
  const request = new ChatRequest(async id => { calls.push(id); return { status: 'cancelled', cancel_requested: true }; }, () => {});
  request.disconnect(); request.acknowledge('late-ack'); await request.stop();
  assert.deepEqual(calls, []); assert.equal(request.subscription.signal.aborted, true);
});
test('already completed cancellation receipt is reported as completed', async () => {
  let result;
  const request = new ChatRequest(async () => ({ status: 'completed', cancel_requested: false }), (_state, _error, receipt) => { result = receipt; });
  request.acknowledge('run'); await request.stop(); assert.equal(result.status, 'completed');
});
