import type { Activity, Analysis } from '../types.ts';

export function withAnalysis(activity: Activity, analysis: Analysis): Activity {
  return {
    ...activity, analysis, awaitingConfirmation: 'report' in analysis || 'independentCharacters' in analysis,
    savedLocally: true, revision: activity.revision + 1,
  };
}

export const stages = {
  prepare: '接收并检查录音',
  transcribe: '转写录音，区分说话人',
  material: '匹配教材和学习内容',
  split: '按教学互动切分录音',
  reading: '逐段分析独立认读情况',
  summary: '汇总识字结果',
};
export type Progress = {
  stage: keyof typeof stages | 'waiting';
  current?: number;
  total?: number;
  kind?: 'character' | 'word' | 'sentence';
  step?: 'prepare' | 'listen' | 'align' | 'feedback' | 'review';
};

function watchProgress(headers: Headers, update: (value: Progress) => void) {
  const controller = new AbortController();
  const { signal } = controller;
  headers.set('X-Analysis-Id', crypto.randomUUID());
  async function poll() {
    try {
      const response = await fetch('/api/analysis-progress', {
        method: 'POST', headers, signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
      });
      const data = response.ok && await response.json();
      if (signal.aborted) return;
      update(data && Object.hasOwn(stages, data.stage) ? data : {stage: 'waiting'});
      if (response.status === 404) return;
    } catch {
      if (signal.aborted) return;
      update({stage: 'waiting'});
    }
    timer = setTimeout(poll, 1000);
  }
  let timer = setTimeout(poll, 400);
  return () => { clearTimeout(timer); controller.abort(); };
}

export async function analyzeRecording(activity: Activity, update?: (value: Progress) => void): Promise<Analysis> {
  if (!activity.audio) throw new Error('找不到原录音，请重新导入后再分析。');
  const headers = new Headers({ 'X-Local-Analysis': '1' });
  const targets = activity.items.map(item => item.text);
  const note = activity.input?.note ?? '';
  const body = new FormData();
  headers.set('X-Audio-Duration-Ms', String(Math.ceil(activity.durationMs)));
  const extension = activity.audio.type.includes('mp4') ? 'm4a' : 'webm';
  body.append('audio', activity.audio, activity.fileName || ('recording.' + extension));
  body.append('note', note);
  body.append('targets', JSON.stringify(targets));
  const unavailable = '暂时无法连接录音分析服务。请检查服务是否已启动，再试一次。';
  const stop = update && watchProgress(headers, update);
  const response = await fetch('/api/analysis', { method: 'POST', headers, body }).catch(() => {
    throw new Error(unavailable);
  }).finally(stop);
  const result = await response.json().catch(() => null);
  if (!response.ok || !result || typeof result !== 'object') throw new Error(result?.error || unavailable);
  const valid = 'report' in result
    ? result.report && ['performances', 'effective', 'adjustments', 'followUp'].every(key => Array.isArray(result.report[key]))
    : typeof result.reason === 'string' || Array.isArray(result.segments)
      || ('independentCharacters' in result && Array.isArray(result.independentCharacters));
  if (!valid) {
    throw new Error('分析结果不完整，请重试。');
  }
  return result;
}
