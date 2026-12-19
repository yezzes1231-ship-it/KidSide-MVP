import test from 'node:test';
import assert from 'node:assert/strict';
import { analyzeRecording } from '../src/lib/analysis.ts';
import { sampleActivities } from '../src/data/samples.ts';

const row = { ...sampleActivities[0], sample: false, audio: new Blob(['test'], {type:'audio/mp4'}), items: [] };
const segments = [{start: 0, end: 900, speaker: 1, text: '大狗'}];

test('first analysis sends audio with duration', async t => {
  t.mock.method(globalThis, 'fetch', async (path: string, request: RequestInit) => {
    assert.equal(path, '/api/analysis');
    const headers = new Headers(request.headers);
    assert.equal(headers.get('X-Audio-Duration-Ms'), String(row.durationMs));
    assert.equal(headers.get('X-Local-Analysis'), '1');
    assert.ok(request.body instanceof FormData);
    assert.equal(request.body.get('targets'), '[]');
    assert.equal((request.body.get('audio') as File).name, 'recording.m4a');
    return Response.json({segments, analysisError:'稍后重试'});
  });
  assert.deepEqual(await analyzeRecording(row), {segments, analysisError:'稍后重试'});
});

test('retries upload the original audio and retain the original note', async t => {
  t.mock.method(globalThis, 'fetch', async (path: string, request: RequestInit) => {
    assert.equal(path, '/api/analysis');
    assert.ok(request.body instanceof FormData);
    assert.equal(request.body.get('note'), '狗');
    assert.ok(request.body.get('audio') instanceof Blob);
    return Response.json({reason: '依据不足', segments});
  });
  const input = {character:'', word:'', sentence:'', note:'狗'};
  assert.deepEqual(await analyzeRecording({...row, input, analysis:{segments}}), {reason:'依据不足', segments});
});

test('a transcript without audio cannot start a new analysis', async t => {
  const request = t.mock.method(globalThis, 'fetch');
  await assert.rejects(analyzeRecording({...row, audio: undefined, analysis: {segments}}), /重新导入/);
  assert.equal(request.mock.callCount(), 0);
});

test('an unavailable backend does not produce an empty report', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response('', {status: 502}));
  await assert.rejects(analyzeRecording(row), /录音分析服务/);
});

test('progress uses the same request ID without resending audio and stops on completion', async t => {
  let id: string | null = null;
  let finish!: (value: Response) => void;
  let signal: AbortSignal | null | undefined;
  const result = new Promise<Response>(resolve => { finish = resolve; });
  const snapshot = {stage: 'reading', current: 2, total: 5, kind: 'word', step: 'feedback'};
  t.mock.method(globalThis, 'fetch', async (path: string, request: RequestInit) => {
    const header = new Headers(request.headers).get('X-Analysis-Id');
    if (path === '/api/analysis') {
      id = header;
      return result;
    }
    assert.ok(id);
    assert.equal(header, id);
    assert.equal(path, '/api/analysis-progress');
    assert.equal(request.body, undefined);
    signal = request.signal;
    return Response.json(snapshot);
  });
  const seen: unknown[] = [];
  await analyzeRecording(row, value => {
    seen.push(value);
    finish(Response.json({segments}));
  });
  assert.deepEqual(seen, [snapshot]);
  assert.ok(signal?.aborted);
});

test('missing progress endpoint does not prevent analysis', async t => {
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    if (path !== '/api/analysis') return new Response('', {status: 404});
    await new Promise(resolve => setTimeout(resolve, 600));
    return Response.json({segments});
  });
  const seen: unknown[] = [];
  assert.deepEqual(await analyzeRecording(row, value => seen.push(value)), {segments});
  assert.deepEqual(seen, [{stage: 'waiting'}]);
});
