import type { Activity, Analysis, TeachingObject } from '../types.ts';

export function withAnalysis(activity: Activity, analysis: Analysis): Activity {
  return {
    ...activity, analysis, awaitingConfirmation: 'report' in analysis || 'independentCharacters' in analysis,
    savedLocally: true, revision: activity.revision + 1,
  };
}

export const stages = {
  prepare: '接收并检查录音',
  transcribe: '转写录音，区分说话人',
  material: '匹配教材原文',
  split: '还原教学互动',
  reading: 'Pi 正在分析认读过程',
  summary: '汇总识字结果',
};
export type Progress = {
  stage: keyof typeof stages | 'waiting';
  message?: string; calls?: number; seconds?: number;
  current?: number;
  total?: number;
  kind?: 'character' | 'word' | 'sentence';
  step?: 'prepare' | 'listen' | 'align' | 'feedback' | 'review';
};

function watchProgress(headers: Headers, update: (value: Progress) => void) {
  const controller = new AbortController();
  const { signal } = controller;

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

// Only local course identifiers from confirmed sessions, never earlier conversations.
export function recentLessons(history: Activity[], currentId: string) {
  return history.filter(a=>a.id!==currentId && !a.sample && !a.awaitingConfirmation &&
    a.analysis && 'independentCharacters' in a.analysis)
    .sort((a,b)=>b.createdAt.localeCompare(a.createdAt)).slice(0,5)
    .flatMap(a=>a.analysis && 'independentCharacters' in a.analysis
      ? [...new Set(a.analysis.pi?.lessonIds ?? [])] : []);
}

export type PiChoice = {model:string; thinking:string};
export const piModels = [
  {id:'deepseek-flash', name:'DeepSeek Flash'},
  {id:'deepseek-v4-pro', name:'DeepSeek V4 Pro'},
];
export function piLabel(model?:string,thinking?:string) {
  if (!model) return '';
  return (piModels.find(m=>m.id===model)?.name || model) + (thinking==='off'?' · 思考关闭':' · 思考开启');
}

export async function analyzeRecording(activity: Activity, update?: (value: Progress) => void, history: Activity[] = [], choice?: PiChoice, targets?: TeachingObject[], signal?: AbortSignal): Promise<Analysis> {
  if (!activity.audio) throw new Error('找不到原录音，请重新导入后再分析。');
  const headers = new Headers({ 'X-Local-Analysis': '1' });
  const jobKey = 'kidside-pi-'+activity.id+'-'+activity.revision;
  const previous = typeof sessionStorage !== 'undefined' && sessionStorage.getItem(jobKey);
  const id = previous || crypto.randomUUID();
  headers.set('X-Analysis-Id', id);
  if (previous) headers.set('X-Resume', '1');
  if (typeof sessionStorage !== 'undefined') sessionStorage.setItem(jobKey, id);
  const clear = () => { if (typeof sessionStorage !== 'undefined') sessionStorage.removeItem(jobKey); };
  const note = activity.input?.note ?? '';
  const body = new FormData();
  headers.set('X-Audio-Duration-Ms', String(Math.ceil(activity.durationMs)));
  const extension = activity.audio.type.includes('mp4') ? 'm4a' : 'webm';
  body.append('audio', activity.audio, activity.fileName || ('recording.' + extension));
  if (choice) {
    body.append('model',choice.model);
    body.append('thinking',choice.thinking);
  }
  body.append('recentLessons', JSON.stringify(recentLessons(history,activity.id).slice(0,100)));
  body.append('note', note);
  body.append('targets', '[]');
  if (targets) body.append('materials',JSON.stringify(targets));
  const unavailable = '暂时无法连接录音分析服务。请检查服务是否已启动，再试一次。';
  const stop = update && watchProgress(headers, update);
  let response: Response;
  let result;
  try {
    response = await fetch('/api/analysis', { method: 'POST', headers, body: previous ? undefined : body, signal });
    result = await response.json().catch(() => null);
    signal?.throwIfAborted();
    clear();
  } catch {
    if (!signal?.aborted) throw new Error(unavailable);
    clear();
    stop?.();
    const cancelled = await fetch('/api/analysis-cancel', {
      method: 'POST', headers, signal: AbortSignal.timeout(10000),
    }).then(r => r.ok).catch(() => false);
    if (!cancelled) throw new Error('已退出本次分析，但未能确认后台任务是否停止。录音仍保留。');
    throw new DOMException('已取消分析', 'AbortError');
  } finally {
    stop?.();
  }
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
