import type { Activity } from '../types';
import { AudioPlayer } from '../components/AudioPlayer';
import { PageHeader } from '../components/ui';

type Props = { activity: Activity; onBack: () => void; onSubmit: () => void; busy: boolean };

export default function Content({ activity, onBack, onSubmit, busy }: Props) {
  const offlinePreview = window.location.protocol === 'file:';
  const result = activity.analysis;
  const reason = result && ('reason' in result ? result.reason : 'analysisError' in result ? result.analysisError : '');
  return <><PageHeader title="录音分析" onBack={onBack} /><div className="page-content content-page">
    <div className="audio-summary"><h1 className="page-title">{activity.fileName || '本次录音'}</h1>
    <p className="page-description">分析后，先确认孩子独立读出的字，再记入识字档案。</p>
    </div>
    <div className="audio-workspace"><AudioPlayer activity={activity} paused={busy} />
    {activity.partial && <p className="notice warning">本次录音中途结束，可以分析已保存的片段。</p>}
    {reason && <p className="notice warning" role="alert">{reason === '具体局限' ? '没有得到有效的识字判断，请重新分析。' : reason}</p>}
    <div className="form-actions">
      <button className="button primary" disabled={busy || offlinePreview || !activity.audio} onClick={onSubmit}>{result ? '重新分析' : '开始分析'}</button>
      <p className="fine-print">{offlinePreview ? '当前为离线预览。请双击项目中的「启动陪你教Web版.command」，在浏览器中分析录音。' : !activity.audio ? '找不到原录音，请重新导入后再分析。' : '每次分析都会将原录音发送至阿里云百炼。配置 DeepSeek 后，系统还可能发送转写和教材内容，用于匹配教材和划分教学片段。'}</p>
    </div>
    </div>
  </div></>;
}
