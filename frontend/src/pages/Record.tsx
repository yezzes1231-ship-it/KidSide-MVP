import { AudioLines, LoaderCircle, Mic, ShieldCheck, Square } from 'lucide-react';
import { TeachingHint } from '../components/TeachingHint';
import { PageHeader } from '../components/ui';
import type { RecordingState } from '../hooks/useRecorder';
import { formatTime } from '../lib/content';
import './Record.css';

type Props = {
  state: RecordingState;
  elapsed: number;
  previewHints: boolean;
  onBack: () => void;
  onStart: () => void;
  onStop: () => void;
  onCancel: () => void;
};

const status = {
  idle: '麦克风待开启', requesting: '等待麦克风授权', recording: '正在录音', finalizing: '正在保存录音',
};
const heights = [6, 11, 9, 17, 24, 13, 20, 32, 18, 10, 16, 25, 12, 7, 10, 5];

export default function Record({ state, elapsed, previewHints, onBack, onStart, onStop, onCancel }: Props) {
  const active = state === 'recording';
  return <><PageHeader title="记录亲子识字互动" onBack={onBack} />
    <div className="reading-session">
      <section className="session-meter" aria-label="录音状态">
        <div className="session-state"><Mic size={15} /><span role="status">{status[state]}</span></div>
        <div className="session-signal">
          <span className="session-time" aria-label="录音时长">{formatTime(elapsed)}</span>
          <div className={'waveform' + (active ? ' live' : '')} aria-hidden="true">
            {heights.map((n, i) => <span key={i} style={{ '--height': n + 'px', '--delay': (-i * 0.13) + 's' } as React.CSSProperties} />)}
          </div>
        </div>
        <p>{state === 'requesting' ? '请允许使用麦克风，授权后会自动开始录音。'
          : active ? '让孩子先试着读一句，读完点「结束并保存」。'
          : state === 'finalizing' ? '保存后就可以回听录音。'
          : '点「开始录音」，录下你和孩子一起读书的声音。'}</p>
      </section>
      <TeachingHint startOpen={previewHints} />
      <div className="session-footer">
        {active ? <button className="button primary" onClick={onStop}><Square size={15} />结束并保存</button>
          : state === 'requesting' ? <button className="button secondary" onClick={onCancel}>取消录音</button>
          : state === 'finalizing' ? <button className="button primary" disabled><LoaderCircle className="spin" size={17} />正在保存…</button>
          : <button className="button primary" onClick={onStart}><AudioLines size={17} />开始录音</button>}
        <p><ShieldCheck size={12} />录音先保存在本机</p>
      </div>
    </div></>;
}
