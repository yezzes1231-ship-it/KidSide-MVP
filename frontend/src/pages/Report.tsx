import { CharacterList } from './Confirmation';
import { useState } from 'react';
import { ArrowRight, Check, ChevronDown, Ear, Lightbulb, MessageCircle, Quote } from 'lucide-react';
import type { Activity, Feedback, Observation, PerformanceResult, Report as ReportType } from '../types';
import { activityDate, countItems, formatTime, KIND_LABELS } from '../lib/content';
import { AudioPlayer } from '../components/AudioPlayer';
import { Badge, Dialog, PageHeader, SampleNotice, SectionHeading } from '../components/ui';

const labels: Record<PerformanceResult, string> = { independent: '本次独立读出', prompted: '提示后读出', repeated: '跟读', incorrect: '本次尚未读准', mixed: '本次表现有变化', not_observed: '未观察到可判断的作答', uncertain: '暂无法判断' };

export default function Report({ activity, report, navigate, independent }: { independent?: string[]; activity: Activity; report: ReportType; navigate: (route: string) => void }) {
  const [expanded, setExpanded] = useState<string[]>([activity.items[0]?.id]);
  const [evidence, setEvidence] = useState<Observation | null>(null);
  const [plan, setPlan] = useState(false);
  const [seek, setSeek] = useState<{ timeMs: number; endMs: number; key: number }>();
  const openEvidence = (value: Observation) => {
    if (report.sample) setEvidence(value);
    else setSeek(previous => ({ timeMs: value.startMs, endMs: value.endMs, key: (previous?.key ?? 0) + 1 }));
  };
  const counts = countItems(activity.items);
  const followUp = report.followUpItemIds.map(id => activity.items.find(item => item.id === id)).filter(item => !!item);
  const feedback = (item: Feedback, type: 'effective' | 'adjustment', index: number) => <article className={`feedback-card ${type}`} key={item.title}><span className="feedback-number">0{index + 1}</span><div><h4>{item.title}</h4><p>{item.text}</p><button className="evidence-link" onClick={() => openEvidence(item.observation)}><Ear size={13} />{report.sample ? '查看示例互动' : '回听依据'} · {formatTime(item.observation.startMs)}<ArrowRight size={12} /></button></div></article>;
  return <><PageHeader title="本次识字报告" onBack={() => navigate('history')} /><div className="page-content report-page">{report.sample ? <SampleNotice /> : <p className="fine-print">本机试用 · 识字报告未经人工校对</p>}<div className="report-intro"><h1>{activity.title ?? '识字报告'}</h1><p>{activityDate(activity.createdAt, activity.timezone)} · 亲子识字记录</p></div>
    {independent && (independent.length ? <CharacterList title="本次独立读出" characters={independent} /> : <p className="section-description">本次未识别出有独立认读依据的字。</p>)}
    <section className="report-overview"><SectionHeading title="本次学过的字词句" /><div className="overview-stats"><div><strong>{formatTime(activity.durationMs)}</strong><span>录音时长</span></div>{counts.map((count, index) => <div key={index}><strong>{count}<small>{index === 2 ? '句' : '个'}</small></strong><span>{['汉字', '词语', '句子'][index]}</span></div>)}</div><div className="overview-content">{Object.entries(KIND_LABELS).map(([kind, label]) => { const list = activity.items.filter(item => item.kind === kind); return list.length ? <div key={kind}><span>{label}</span><p>{list.map(item => item.text).join(kind === 'sentence' ? ' / ' : '、')}</p></div> : null; })}</div><AudioPlayer activity={activity} seek={seek} /></section>
    <div className="report-columns">
    <section className="report-section"><SectionHeading title="孩子是怎么读的" /><p className="section-description">只描述本次互动，不为孩子的能力下结论。</p>{!activity.items.length && <p>录音中未能确定具体教学内容，暂时无法逐项判断孩子的作答。</p>}<div className="performance-list">{activity.items.map(item => { const result = report.performances.find(performance => performance.itemId === item.id); if (!result) return null; const open = expanded.includes(item.id); return <article className={`performance-item ${open ? 'open' : ''}`} key={item.id}><button className="performance-toggle" aria-expanded={open} onClick={() => setExpanded(current => open ? current.filter(id => id !== item.id) : [...current, item.id])}><span className={`performance-word ${item.kind}`}>{item.text}</span><Badge tone={result.result === 'independent' ? 'green' : result.result === 'not_observed' || result.result === 'uncertain' ? 'muted' : 'orange'}>{labels[result.result]}</Badge><ChevronDown size={15} /></button>{open && <div className="performance-detail"><p>{result.note}</p>{result.observation && <button className="evidence-link" onClick={() => openEvidence(result.observation!)}><Ear size={13} />{report.sample ? '查看示例互动' : '回听依据'} · {formatTime(result.observation.startMs)}<ArrowRight size={12} /></button>}</div>}</article>; })}</div>{!!followUp.length && <div className="followup-note"><span>下次可以再看看</span><div className="content-chips">{followUp.map(item => <span className="content-chip" key={item.id}>{item.text}</span>)}</div><p>待关注意味着可以继续观察或复习，不等于“未掌握”。</p></div>}</section>
    <div className="report-advice"><section className="report-section"><SectionHeading title="教孩子认字时可以怎么做" /><h3 className="feedback-heading"><span><Check size={13} /></span>这些做法，可以继续</h3>{!report.effective.length && <p>本次没有足够依据指出具体的有效做法。</p>}{report.effective.map((item, index) => feedback(item, 'effective', index))}<h3 className="feedback-heading adjustment"><span><Lightbulb size={13} /></span>下一次，可以试试</h3>{!report.adjustments.length && <p>本次没有足够依据提出具体调整建议。</p>}{report.adjustments.map((item, index) => feedback(item, 'adjustment', index))}</section>
    <section className="plan-card"><span className="plan-icon"><MessageCircle size={25} strokeWidth={1.5} /></span><div><h3>下次可以练什么</h3><p>围绕这次的字词与互动，<br />找到适合你们的教学方法。</p></div><button className="button secondary" onClick={() => setPlan(true)}>查看教学方案<ArrowRight size={16} /></button></section>
    </div></div>
    <section className="report-summary"><Quote size={25} strokeWidth={1.3} /><h2>本次识字小结</h2><p>{report.summary}</p></section>
    {report.sample && <p className="report-end">以上为虚构示例 · 仅展示反馈结构与交互</p>}
  </div>{evidence && <Dialog title="示例中的这段互动" onClose={() => setEvidence(null)} icon={<Ear size={30} strokeWidth={1.5} />}><span className="evidence-time">{formatTime(evidence.startMs)} — {formatTime(evidence.endMs)}</span><blockquote className="evidence-quote">{evidence.text}</blockquote><p>这是为展示报告结构编写的示例对话，未附真实音频。真实报告需引用同一次录音的有效片段。</p></Dialog>}{plan && <Dialog title="教学方案功能筹备中" onClose={() => setPlan(false)}><p>未来，你可以围绕本次内容和反馈，获得复习句子与亲子游戏灵感。</p><p>这次可以先从报告里的一条建议开始，慢慢尝试。</p></Dialog>}</>;
}
