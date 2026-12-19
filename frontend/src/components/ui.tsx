import { useEffect, useRef, type ReactNode } from 'react';
import { ArrowLeft, ArrowUpRight, Check, ChevronRight, Clock3, FileText, Headphones, Info, BookOpen, X } from 'lucide-react';
import type { Activity } from '../types';
import { activityDate, countItems, formatTime, reportItems } from '../lib/content';

export function Brand() {
  return <>
    <span className="brand-stamp" aria-hidden="true">字</span>
    <span>KidSide 陪你教<span className="brand-caption">｜亲子识字吧</span></span>
  </>;
}

export function PageHeader({ title, onBack, children }: { title: string; onBack: () => void; children?: ReactNode }) {
  return <header className="page-header"><button className="icon-button" onClick={onBack} aria-label="返回"><ArrowLeft size={21} /></button><h1>{title}</h1><div className="header-end">{children}</div></header>;
}

export function SectionHeading({ eyebrow, title, children }: { eyebrow?: string; title: string; children?: ReactNode }) {
  return <div className="section-heading"><div>{eyebrow && <span className="eyebrow">{eyebrow}</span>}<h2>{title}</h2></div>{children}</div>;
}

export function Badge({ children, tone = 'green' }: { children: ReactNode; tone?: 'green' | 'orange' | 'muted' }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function statusLabel(activity: Activity) {
  if (activity.awaitingConfirmation) return '待确认识字结果';
  if (activity.analysis) return 'reason' in activity.analysis ? '证据不足' : ('report' in activity.analysis || 'independentCharacters' in activity.analysis) ? '可看报告' : '待生成报告';
  if (activity.status === 'awaiting_content') return '待分析';
  return ({ published: '报告已就绪', analyzing: '分析中', awaiting_review: '待人工校对', insufficient_evidence: '证据不足', failed: '分析失败' })[activity.status];
}

export function ActivityCard({ activity, onClick }: { activity: Activity; onClick: () => void }) {
  const items = reportItems(activity);
  const counts = countItems(items);
  const content = ['汉字', '词语', '句子'].map((label, i) => counts[i] ? i === 2 ? `${counts[i]} 句` : `${counts[i]} 个${label}` : '').filter(Boolean).join(' · ');
  return <button className="activity-card" onClick={onClick}>
    <div className="activity-icon">{activity.status === 'published' ? <FileText size={22} strokeWidth={1.5} /> : <Headphones size={22} strokeWidth={1.5} />}</div>
    <div className="activity-main"><div className="activity-top"><span className="activity-date">{activityDate(activity.createdAt, activity.timezone)}</span>{activity.sample && <span className="sample-label">示例</span>}</div>
      <h3>{activity.title ?? (items.length ? `共读「${items.slice(0, 3).map(item => item.text).join('、')}」` : activity.fileName || '一段识字录音')}</h3>
      <div className="activity-meta"><Clock3 size={11} /><span>{formatTime(activity.durationMs)}</span><span className="meta-dot">·</span><span>{content || '识字录音'}</span></div>
      <span className={`activity-status ${activity.status === 'published' ? '' : 'pending'}`}>{activity.status === 'published' && <Check size={11} />}{statusLabel(activity)}</span>
    </div><ChevronRight className="card-arrow" size={17} />
  </button>;
}

export type DialogProps = { title: string; children: ReactNode; onClose: () => void; actions?: ReactNode; icon?: ReactNode };
export function Dialog({ title, children, onClose, actions, icon }: DialogProps) {
  const container = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const element = container.current;
    const oldOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    element?.querySelector<HTMLElement>('button, input, select, textarea')?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') closeRef.current();
      if (event.key === 'Tab' && element) {
        const focusable = Array.from(element.querySelectorAll<HTMLElement>('button:not(:disabled), input, select, textarea, [tabindex="0"]'));
        const first = focusable[0], last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = oldOverflow; previous?.focus(); };
  }, []);
  return <div className="dialog-backdrop" onClick={event => { if (event.target === event.currentTarget) onClose(); }}><div className={`dialog${title === '识字档案' ? ' archive-dialog' : ''}`} role="dialog" aria-modal="true" aria-labelledby="dialog-title" ref={container}><button className="icon-button dialog-close" onClick={onClose} aria-label="关闭"><X size={20} /></button><div className="dialog-illustration">{icon ?? <BookOpen size={31} strokeWidth={1.5} />}</div><h2 id="dialog-title">{title}</h2><div className="dialog-body">{children}</div><div className="dialog-actions">{actions ?? <button className="button primary" onClick={onClose}>知道了</button>}</div></div></div>;
}

export function SampleNotice({ compact = false }: { compact?: boolean }) {
  return <div className={`sample-notice ${compact ? 'compact' : ''}`}><Info size={15} /><p>{compact ? '示例内容，仅用于体验界面' : '这是一份虚构的报告示例，用于体验反馈结构，不代表真实录音分析结果。'}</p></div>;
}

export function TextLink({ children, onClick }: { children: ReactNode; onClick: () => void }) {
  return <button className="text-link" onClick={onClick}>{children}<ArrowUpRight size={14} /></button>;
}
