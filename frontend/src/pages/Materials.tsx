import { useEffect, useRef, useState } from 'react';
import { BookOpen, FileText, Paperclip, Plus, Upload, X } from 'lucide-react';
import { Dialog } from '../components/ui';
import { materialKinds, materialStorage, type MaterialKind, type TeachingMaterial } from '../lib/materials';
import './Materials.css';

const blank = () => ({ title: '', kind: '识字教材' as MaterialKind, content: '', attachment: undefined as File | undefined });
const newest = (materials: TeachingMaterial[]) => [...materials].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));

export default function Materials() {
  const [materials, setMaterials] = useState<TeachingMaterial[]>([]);
  const [draft, setDraft] = useState(blank);
  const [editing, setEditing] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<TeachingMaterial | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const input = useRef<HTMLInputElement>(null);
  const title = useRef<HTMLInputElement>(null);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    let cancelled = false;
    materialStorage.all().then(list => { if (!cancelled) setMaterials(newest(list)); })
      .catch(() => { if (!cancelled) setError('暂时无法读取本机教学材料，请检查浏览器存储权限。'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);
  const reset = () => { setDraft(blank()); setEditing(null); setError(''); setNotice(''); if (input.current) input.current.value = ''; };
  const chooseFile = async (file?: File) => {
    if (!file) return;
    if (file.size > 15 * 1024 * 1024) { setError('单份附件请小于 15 MB。'); return; }
    setError('');
    setBusy(true);
    try {
      const text = /\.(txt|md)$/i.test(file.name) ? await file.text() : '';
      setDraft(previous => ({ ...previous, title: previous.title || file.name.replace(/\.[^.]+$/, ''), attachment: file, content: previous.content || text }));
    } catch { setError('无法读取此文件，请重新选择。'); }
    finally { setBusy(false); if (input.current) input.current.value = ''; }
  };
  const save = async () => {
    if (busy || !draft.title.trim() || (!draft.content.trim() && !draft.attachment)) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const material: TeachingMaterial = { id: editing ?? crypto.randomUUID(), title: draft.title.trim(), kind: draft.kind, content: draft.content.trim(), attachment: draft.attachment, updatedAt: new Date().toISOString() };
      await materialStorage.save(material);
      setMaterials(previous => newest([material, ...previous.filter(item => item.id !== material.id)]));
      reset(); setNotice('教学材料已保存到本机。');
    } catch { setError('保存失败，请检查浏览器存储空间和权限。'); }
    finally { setBusy(false); }
  };
  const edit = (material: TeachingMaterial) => {
    setEditing(material.id); setDraft({ title: material.title, kind: material.kind, content: material.content, attachment: material.attachment }); setNotice(''); setError('');
    form.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }); title.current?.focus();
  };
  const remove = async () => {
    if (!deleting || busy) return;
    setBusy(true); setError('');
    try {
      await materialStorage.remove(deleting.id);
      setMaterials(previous => previous.filter(item => item.id !== deleting.id));
      if (editing === deleting.id) reset();
      setNotice('教学材料已删除。');
    } catch { setError('删除失败，请重试。'); }
    finally { setDeleting(null); setBusy(false); }
  };
  const download = (file: File) => {
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url; link.download = file.name; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return <div className="page-content materials-page">
    <header><h1 className="page-title">教学材料录入</h1><p className="page-description">记录亲子识字使用的教材、绘本和字卡，整理具体的识字内容。</p></header>
    <div className="materials-layout">
      <form ref={form} className="material-form" onSubmit={event => { event.preventDefault(); void save(); }}>
        <div className="material-form-heading"><h2>{editing ? '编辑材料' : '录入教学材料'}</h2>{editing && <button className="text-link" type="button" onClick={reset}>新建材料<Plus size={15}/></button>}</div>
        <label htmlFor="material-title">材料名称</label>
        <input ref={title} id="material-title" required maxLength={100} value={draft.title} onChange={event => setDraft(previous => ({ ...previous, title: event.target.value }))} placeholder="例如：四五快读 第三课" />
        <label htmlFor="material-kind">材料类型</label>
        <select id="material-kind" value={draft.kind} onChange={event => setDraft(previous => ({ ...previous, kind: event.target.value as MaterialKind }))}>{materialKinds.map(kind => <option key={kind}>{kind}</option>)}</select>
        <label htmlFor="material-content">教学内容</label>
        <textarea id="material-content" rows={6} value={draft.content} onChange={event => setDraft(previous => ({ ...previous, content: event.target.value }))} placeholder={'在这里录入教材中的字、词和句子。\n也可以粘贴绘本原文。'} />
        <label>材料附件（可选）</label>
        <input ref={input} className="visually-hidden" type="file" accept=".txt,.md,.pdf,.docx,image/*" aria-label="上传教学材料附件" onChange={event => void chooseFile(event.target.files?.[0])} />
        {draft.attachment ? <div className="material-attachment"><Paperclip size={17}/><span>{draft.attachment.name}</span><button type="button" className="icon-button" onClick={() => setDraft(previous => ({ ...previous, attachment: undefined }))} aria-label="移除附件"><X size={17}/></button></div>
          : <button className="material-upload" type="button" disabled={busy} onClick={() => input.current?.click()}><Upload size={19} strokeWidth={1.6}/><span>选择文件<small>TXT、MD、PDF、DOCX 或图片 · 15 MB 以内</small></span></button>}
        <p className="fine-print">TXT、MD 可自动填入文字内容；其他附件可保存，暂不支持自动提取文字。</p>
        {error && <p className="notice warning" role="alert">{error}</p>}
        {notice && <p className="notice sample-notice" role="status">{notice}</p>}
        <button className="button primary material-save" disabled={busy || loading || !draft.title.trim() || (!draft.content.trim() && !draft.attachment)} type="submit">{busy ? '处理中…' : editing ? '保存修改' : '保存教学材料'}</button>
      </form>
      <section className="material-list" aria-labelledby="material-list-title">
        <div className="material-list-heading"><h2 id="material-list-title">已录入材料</h2><span>{materials.length} 份</span></div>
        <p className="fine-print material-local-note">材料仅保存在当前浏览器，供查阅。录音分析无需在此录入。</p>
        {loading ? <p className="fine-print">正在读取材料…</p> : !materials.length ? <div className="empty-state material-empty"><BookOpen size={32} strokeWidth={1.3}/><h2>还没有教学材料</h2><p>录入第一份教材或绘本，建立自己的教学材料库。</p></div> : <div className="material-items">{materials.map(material => <article key={material.id} className="material-item">
          <div className="material-item-icon"><FileText size={21} strokeWidth={1.5}/></div>
          <div className="material-item-main"><h3>{material.title}</h3><p className="fine-print">{material.kind} · {new Date(material.updatedAt).toLocaleDateString('zh-CN')}</p>
            {material.content && <p className="material-preview">{material.content}</p>}
            {material.attachment && <button className="text-link material-file-link" onClick={() => download(material.attachment!)}><Paperclip size={14}/>{material.attachment.name}</button>}
            <div className="material-item-actions"><button className="text-link" disabled={busy} onClick={() => edit(material)}>编辑</button><button className="text-link danger-text" disabled={busy} onClick={() => setDeleting(material)}>删除</button></div>
          </div>
        </article>)}</div>}
      </section>
    </div>
    {deleting && <Dialog title="删除教学材料？" onClose={() => { if (!busy) setDeleting(null); }} actions={<><button className="button primary" disabled={busy} onClick={() => void remove()}>确认删除</button><button className="button quiet" disabled={busy} onClick={() => setDeleting(null)}>取消</button></>}><p>「{deleting.title}」将从本机材料库中删除，不会影响已有识字记录。</p></Dialog>}
  </div>;
}
