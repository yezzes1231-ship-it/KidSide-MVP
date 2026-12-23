import { useRef, useState } from 'react';
import { BookOpen, Paperclip, Upload, X } from 'lucide-react';
import {piModels, type PiChoice} from '../lib/analysis';
import type { Activity } from '../types';
import { EMPTY_INPUT, KIND_LABELS } from '../lib/content';
import { AudioPlayer } from '../components/AudioPlayer';
import { PageHeader } from '../components/ui';

const fields = [
  { kind: 'character', hint: '可连续输入', example: '日月山水' },
  { kind: 'word', hint: '用顿号或换行分隔', example: '太阳、月亮、小山' },
  { kind: 'sentence', hint: '每行一句', example: '太阳从山后升起来了。' },
] as const;

type Props = {
  activity: Activity;
  onBack: () => void;
  onSubmit: (current: Activity, choice: PiChoice) => void;
  busy: boolean;
  onSave: (current: Activity, next: Activity) => Promise<boolean>;
};

const prefKey='kidside.pi.choice';
function savedChoice(): PiChoice {
  try {
    const pref=JSON.parse(localStorage.getItem(prefKey) || 'null');
    if (pref && piModels.some(m=>m.id===pref.model) && ['off','medium'].includes(pref.thinking)) return pref;
  } catch { /* Storage can be disabled. */ }
  return {model:piModels[0].id,thinking:'medium'};
}

export default function Content({ activity, onBack, onSubmit, busy, onSave }: Props) {
  const [choice,setChoice]=useState(savedChoice);
  const select=(patch:Partial<PiChoice>)=>{
    const next={...choice,...patch};
    setChoice(next);
    try {localStorage.setItem(prefKey,JSON.stringify(next))} catch { /* Keep this selection in memory. */ }
  };
  const picker = useRef<HTMLInputElement>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [input, setInput] = useState(activity.input ?? EMPTY_INPUT);
  const dirty = fields.some(({ kind }) => input[kind] !== (activity.input?.[kind] ?? ''));
  const files = activity.lessonFiles ?? [];
  const saveMaterials = async (lessonFiles = files) => {
    if (busy || saving) return;
    if (!dirty && lessonFiles === files) return activity;
    setError('');
    setSaving(true);
    const next = { ...activity, input, lessonFiles, savedLocally: true, revision: activity.revision + 1 };
    try { return await onSave(activity, next) ? next : undefined; }
    finally { setSaving(false); }
  };
  const submit = async () => {
    const current = await saveMaterials();
    if (current) onSubmit(current, choice);
  };
  const addFiles = (selected: File[]) => {
    if (!selected.length) return;
    const next = [...files];
    for (const file of selected) {
      if (!/\.(txt|md|pdf|docx)$/i.test(file.name) && !file.type.startsWith('image/'))
        return setError('请选择图片、PDF、DOCX、TXT 或 MD 文件。');
      if (!file.size) return setError('文件为空，请重新选择。');
      if (file.size > 15 * 1024 * 1024) return setError('每份材料不能超过 15 MB。');
      if (next.some(item => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified)) continue;
      next.push(file);
    }
    if (next.length === files.length) return setError('所选材料已添加。');
    void saveMaterials(next);
  };
  const offlinePreview = window.location.protocol === 'file:';
  const result = activity.analysis;
  const reason = result && ('reason' in result ? result.reason : 'analysisError' in result ? result.analysisError : '');
  return <><PageHeader title="录音分析" onBack={async () => { if (await saveMaterials()) onBack(); }} /><div className="page-content content-page">
    <div className="audio-summary"><h1 className="page-title">{activity.fileName || '本次录音'}</h1>
    <p className="page-description">分析后，先确认孩子独立读出的字，再记入识字档案。</p>
    </div>
    <div className="audio-workspace"><AudioPlayer activity={activity} paused={busy} />
    {activity.partial && <p className="notice warning">本次录音中途结束，可以分析已保存的片段。</p>}
    <details className="lesson-draft" open={!!(files.length || fields.some(f=>activity.input?.[f.kind]))}>
      <summary>本次教学材料（选填，仅本机保存）</summary>
    <section className="audio-card lesson-files" aria-label="本次教学材料">
      <div className="audio-card-title"><BookOpen size={16} /><strong>本次教学材料</strong><span>选填</span></div>
      <div className="lesson-fields">
        {fields.map(({ kind, hint, example }) => <label key={kind}>
          {KIND_LABELS[kind]}<small>{hint}</small>
          <textarea rows={kind === 'sentence' ? 2 : 1} placeholder={example}
            disabled={busy || saving} value={input[kind] ?? ''}
            onChange={event => setInput({ ...input, [kind]: event.target.value })} />
        </label>)}
      </div>
      <input ref={picker} hidden type="file" multiple accept=".txt,.md,.pdf,.docx,image/*"
        aria-label="选择本次教学材料" disabled={busy || saving} onChange={event => {
          const selected = Array.from(event.currentTarget.files ?? []);
          event.currentTarget.value = '';
          addFiles(selected);
        }} />
      {files.map((file, index) => <div className="lesson-file" key={index}>
        <Paperclip size={15} /><span title={file.name}>{file.name}</span>
        <small>{file.size < 1048576 ? Math.ceil(file.size / 1024) + ' KB' : (file.size / 1048576).toFixed(1) + ' MB'}</small>
        <button className="icon-button" aria-label={'移除 ' + file.name} disabled={busy || saving}
          onClick={() => void saveMaterials(files.filter((_, i) => i !== index))}><X size={16} /></button>
      </div>)}
      <div className="lesson-picker">
        <button className="text-link" disabled={busy || saving} onClick={() => picker.current?.click()}>
          <Upload size={15} />{files.length ? '继续添加' : '上传材料'}
        </button>
        <small>图片、PDF、DOCX、TXT、MD，每份 ≤ 15 MB</small>
      </div>
      <div className="lesson-save">
        <p className="audio-footnote" role="status">
          {saving ? '保存中…' : dirty ? '文字尚未保存。' : activity.input ? '已保存。' : ''}
          文字和附件仅保存在此浏览器，暂不参与分析。
        </p>
        {dirty && <button className="text-link" disabled={busy || saving}
          onClick={() => void saveMaterials()}>保存文字</button>}
      </div>
      {error && <p className="inline-error" role="alert">{error}</p>}
    </section>
    </details>
    {reason && <p className="notice warning" role="alert">{reason === '具体局限' ? '没有得到有效的识字判断，请重新分析。' : reason}</p>}
        <div className="pi-options">
          <label>分析模型
            <select disabled={busy} value={choice.model} onChange={e=>select({model:e.target.value})}>
              {piModels.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </label>
          <label>深度思考
            <select disabled={busy} value={choice.thinking} onChange={e=>select({thinking:e.target.value})}>
              <option value="medium">开启（高）</option>
              <option value="off">关闭</option>
            </select>
          </label>
        </div>
    <div className="form-actions">
      <button className="button primary" disabled={busy || saving || offlinePreview || !activity.audio} onClick={submit}>{result ? '重新分析' : '开始分析'}</button>
      <p className="fine-print">{offlinePreview ? '当前为离线预览。请双击项目中的「启动陪你教Web版.command」，在浏览器中分析录音。' : !activity.audio ? '找不到原录音，请重新导入后再分析。' : '没有对应的存档转写时，录音会发送至阿里云百炼生成转写。Pi 使用本机 Whisper 复听，并将转写、音高和教材等上下文发送至 DeepSeek 分析，可能产生费用。运行日志包含转写与分析依据，保存在本机。'}</p>
    </div>
    </div>
  </div></>;
}
