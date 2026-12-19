import { ArrowRight, Check, FileText, Hourglass, Info, AudioLines } from 'lucide-react';
import type { Activity } from '../types';
import { AudioPlayer } from '../components/AudioPlayer';
import { Badge, PageHeader, SampleNotice } from '../components/ui';
import { activityDate, KIND_LABELS, reportItems } from '../lib/content';

export default function ActivityDetail({ activity, navigate, retrySave }: { activity: Activity; navigate: (route: string) => void; retrySave: () => void }) {
  const items = reportItems(activity);
  const published = activity.status === 'published';
  return <><PageHeader title="识字记录" onBack={() => navigate('history')} /><div className="page-content detail-page">{activity.sample && <SampleNotice compact />}<span className="eyebrow">{activityDate(activity.createdAt, activity.timezone)} · 识字录音</span><h1 className="page-title">{activity.title ?? '本次识字记录'}</h1><p className="page-description">在这里回听录音、查看本次字词。</p><AudioPlayer activity={activity} />
    {!activity.sample && !activity.savedLocally && <div className="notice warning"><Info size={17} /><div><p>本机保存未成功。录音仅在当前页面内，离开可能丢失。</p><button className="text-link" onClick={retrySave}>重试保存</button></div></div>}
    <section className="detail-content"><h2>本次字词和句子</h2>{items.length ? Object.entries(KIND_LABELS).map(([kind, label]) => { const list = items.filter(item => item.kind === kind); return list.length ? <div className="detail-content-group" key={kind}><div><span>{label}</span><span>{list.length} {kind === 'sentence' ? '句' : '个'}</span></div><div className="content-chips">{list.map(item => <span className={`content-chip ${kind}`} key={item.id}>{item.text}</span>)}</div></div> : null; }) : <p className="muted-copy">生成报告后，这里会列出录音里的字词和句子。</p>}</section>
    {activity.analysis && <button className="button primary" onClick={() => navigate('report/' + activity.id)}>查看本次识字报告<ArrowRight size={16} /></button>}
    {!activity.analysis && <div className={`report-entry ${published ? 'ready' : ''}`}><span className="report-entry-icon">{published ? <FileText size={24} strokeWidth={1.4} /> : activity.status === 'awaiting_review' ? <Hourglass size={24} strokeWidth={1.4} /> : <AudioLines size={25} strokeWidth={1.4} />}</span><Badge tone={published ? 'green' : 'orange'}>{published ? '报告已就绪' : activity.status === 'awaiting_review' ? '待人工校对' : '待提交分析'}</Badge><h2>{published ? '看看孩子这次读了哪些字' : activity.status === 'awaiting_review' ? '报告正在校对' : '用这段录音生成识字报告'}</h2><p>{published ? '报告里可以查看每个字的读法和对应的录音片段。' : activity.status === 'awaiting_review' ? '报告草稿不会提前展示。完成校对并正式发布后，才能在这里查看。' : '提交后会整理录音中读到或教过的字词。'}</p>
      {published ? <button className="button primary" onClick={() => navigate(`report/${activity.id}`)}>查看本次识字报告<ArrowRight size={16} /></button> : activity.status === 'awaiting_content' ? <button className="button primary" onClick={() => navigate(`content/${activity.id}`)}>{'准备分析录音'}<ArrowRight size={16} /></button> : <div className="awaiting-message"><Hourglass size={15} />{activity.sample ? '示例状态 · 用于体验待校对页面' : '等待处理，请稍后回看'}</div>}
    </div>}
    {!activity.sample && <div className="local-state"><Check size={14} /><p>{activity.savedLocally ? '音频和草稿已保存在当前浏览器。' : '尚未可靠保存，请先重试保存。'}</p></div>}
  </div></>;
}
