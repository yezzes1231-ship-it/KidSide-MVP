import { CheckCircle2, Circle, LoaderCircle } from 'lucide-react';
import { stages, type Progress } from '../lib/analysis';

const kinds = { character: '单字', word: '词语', sentence: '句子' };
const steps = {
  prepare: '准备音频片段',
  listen: '听辨孩子的读音',
  align: '逐字核对教材',
  feedback: '判断家长的提示与反馈',
  review: '复核独立认读结果',
};

function detail({ stage, current, total, step, kind }: Progress) {
  if (stage === 'transcribe') return `第 ${current} / ${total} 个转写区间`;
  if (stage === 'reading') return [
    `第 ${current} / ${total} 段`, kind && kinds[kind], step && steps[step],
  ].filter(Boolean).join(' · ');
}

export default function AnalysisProgress({ progress }: { progress: Progress }) {
  const active = Object.keys(stages).indexOf(progress.stage);
  const description = detail(progress);
  return <div className="import-overlay analysis-overlay">
    <section className="analysis-progress" role="status" aria-atomic="true">
      <h2>正在分析录音</h2>
      <p>{active < 0 ? '暂时无法获取进度，请保持页面打开。' : '请保持页面打开，完成后会自动显示结果。'}</p>
      <ol>
        {Object.entries(stages).map(([key, label], i) => {
          const done = i < active;
          const current = i === active;
          const Icon = done ? CheckCircle2 : current ? LoaderCircle : Circle;
          return <li key={key} className={done ? 'done' : ''} aria-current={current ? 'step' : undefined}>
            <Icon size={18} className={current ? 'spin' : ''} aria-hidden />
            <span>{label}{current && description && <small>{description}</small>}</span>
          </li>;
        })}
      </ol>
    </section>
  </div>;
}
