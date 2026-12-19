import { useMemo, useState } from 'react';
import { ArrowRight, ArrowUpRight, AudioLines, BookOpen, Search, X } from 'lucide-react';
import type { Activity } from '../types';
import { activityDate, reportItems } from '../lib/content';
import { characterCollection } from '../lib/characterCollection';
import { ActivityCard, Dialog } from '../components/ui';
import './Archive.css';

function StorybookBanner({ nickname, read, navigate }: { nickname: string; read: Set<string>; navigate: (route: string) => void }) {
  const [open, setOpen] = useState(false);
  const [theme, setTheme] = useState('日常生活');
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const brief = `请为孩子定制一本以「${theme}」为主题的亲子识字绘本。优先使用以下已独立认读的汉字：${[...read].join('、')}。故事自然连贯，采用简短的句子；如需使用档案外汉字，请单独标注，便于家长辅助阅读。`;
  return <>
    <section className="storybook-banner" aria-labelledby="storybook-title">
      <div className="storybook-copy">
        <h2 id="storybook-title">把认识的字，变成自己的故事</h2>
        <p>根据{nickname}的识字档案定制专属绘本，让已经认识的字在故事里再次相遇。</p>
        <button className="button primary storybook-action" onClick={() => { setOpen(true); setCopied(false); setCopyError(false); }}>定制专属绘本<ArrowRight size={17} /></button>
      </div>
      <div className="storybook-art" aria-hidden="true">
        <div className="storybook-orbit" />
        <div className="storybook-star star-one">✦</div><div className="storybook-star star-two">✧</div><div className="storybook-star star-three">·</div>
        <div className="storybook-back" />
        <div className="storybook-book"><div className="storybook-page book-left"><div className="storybook-sun" /><div className="storybook-hill" /><div className="storybook-hill hill-second" /><i /><i /></div><div className="storybook-page book-right"><span>我的<br />小故事</span><i /><i /><i /></div></div>
      </div>
    </section>
    {open && <Dialog title="定制专属绘本" onClose={() => setOpen(false)} icon={<BookOpen size={30} strokeWidth={1.4} />} actions={
      read.size ? <>
        <button className="button primary" onClick={async () => { try { await navigator.clipboard.writeText(brief); setCopied(true); setCopyError(false); } catch { setCopied(false); setCopyError(true); } }}>{copied ? '已复制定制需求' : '复制定制需求'}</button>
        <button className="button quiet" onClick={() => setOpen(false)}>关闭</button>
      </> : <button className="button primary" onClick={() => { setOpen(false); navigate('home'); }}>去记录亲子识字互动</button>
    }>
      {read.size ? <div className="storybook-form">
        <p>已选用档案中确认的 {read.size} 个汉字。选择故事主题，准备你的绘本定制需求。</p>
        <label>故事主题<select value={theme} onChange={event => { setTheme(event.target.value); setCopied(false); setCopyError(false); }}>{['日常生活', '动物朋友', '自然探索', '奇妙冒险', '校园生活'].map(item => <option key={item}>{item}</option>)}</select></label>
        <label>定制需求<textarea aria-label="绘本定制需求" value={brief} readOnly rows={5} /></label>
        {copyError && <p className="notice warning" role="alert">浏览器未允许复制，可以选中上方的文字手动复制。</p>}
        <p className="fine-print">当前可准备并复制定制需求，绘本自动生成服务尚未接入。</p>
      </div> : <p>先记录一次亲子识字互动并确认汉字，就能根据孩子已认识的字准备专属绘本。</p>}
    </Dialog>}
  </>;
}

export default function History({ nickname, activities, navigate }: { nickname: string; activities: Activity[]; navigate: (route: string) => void }) {
  const { read } = useMemo(() => characterCollection([], activities), [activities]);
  const known = [...read];
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [samples, setSamples] = useState(false);
  const visible = useMemo(() => activities.filter(activity => {
    if (!samples && activity.sample) return false;
    const hasReport = activity.status === 'published' || !!(activity.analysis && ('report' in activity.analysis || 'independentCharacters' in activity.analysis));
    if (filter === 'draft' && (hasReport || activity.status === 'awaiting_review')) return false;
    if (filter === 'pending' && !activity.awaitingConfirmation) return false;
    if (filter === 'report' && !hasReport) return false;
    const searchable = [activity.title, activity.fileName, activity.input?.note, activity.createdAt,
      activityDate(activity.createdAt, activity.timezone), reportItems(activity).map(item => item.text).join(' '), activity.analysis && 'independentCharacters' in activity.analysis ? activity.analysis.independentCharacters.join(' ') : ''].join(' ');
    return searchable.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase());
  }), [activities, query, filter, samples]);
  const realCount = activities.filter(activity => !activity.sample).length;
  return <div className="page-content archive-page">
    <header className="archive-heading"><h1 className="page-title">识字档案</h1><span>{nickname}的识字成长记录</span></header>
    <section className="known-section" aria-labelledby="known-title">
      <div className="known-overview"><h2 id="known-title">已经认识的汉字</h2><div className="known-count"><strong>{read.size}</strong><span>个字</span></div><p className="fine-print">已确认的独立认读汉字，自动去重</p></div>
      <div className="known-characters">
        {known.length ? <div className="known-grid" aria-label="全部已认识的汉字">{known.map(character => <span key={character}>{character}</span>)}</div> :
          <div className="known-empty"><BookOpen size={30} strokeWidth={1.3}/><p>确认识字结果后，认识的汉字会在这里积累。</p><button className="text-link" onClick={() => navigate('home')}>开始记录<ArrowRight size={15}/></button></div>}
      </div>
    </section>
    <StorybookBanner nickname={nickname} read={read} navigate={navigate} />
    <section className="history-page archive-history" aria-labelledby="records-title"><div className="history-heading"><h2 id="records-title">识字记录</h2>
    <div className="history-count"><span><strong>{realCount}</strong> 次记录</span></div></div>
    <label className="search-field"><Search size={17} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="搜索字词、日期或录音名称" aria-label="搜索记录" />{query && <button className="icon-button" onClick={() => setQuery('')} aria-label="清空搜索"><X size={15} /></button>}</label>
    <div className="filter-tabs" role="tablist" aria-label="记录状态">{[['all', '全部'], ['draft', '待分析'], ['pending', '待确认'], ['report', '有报告']].map(([value, label]) => <button role="tab" aria-selected={filter === value} key={value} className={filter === value ? 'active' : ''} onClick={() => setFilter(value)}>{label}</button>)}</div>
    <div className="archive-record-tools"><button className="text-link" onClick={() => navigate('report/sample-nature')}>示例报告<ArrowUpRight size={13}/></button><label className="sample-toggle"><input type="checkbox" checked={samples} onChange={event => setSamples(event.target.checked)} /><span>展示体验示例</span></label></div>
    <div className="activity-list history-list">{visible.map(activity => <ActivityCard key={activity.id} activity={activity} onClick={() => navigate(`activity/${activity.id}`)} />)}</div>
    {!visible.length && <div className="empty-state"><span><AudioLines size={32} strokeWidth={1.3} /></span><h2>{query ? '没找到相关记录' : '暂无符合条件的记录'}</h2><p>{query ? '换一个字词，或试试其他分类。' : '完成录音或导入后，会自动保存在这里。'}</p><button className="button secondary" onClick={() => query ? setQuery('') : navigate('home')}>{query ? '清空搜索' : '回到首页'}</button></div>}
    {!!visible.length && <p className="list-end"><span />已是全部记录<span /></p>}
    </section>
  </div>;
}
