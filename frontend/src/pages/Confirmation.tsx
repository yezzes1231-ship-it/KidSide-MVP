import ObjectEditor from './ObjectEditor';
import {piLabel, type PiChoice} from '../lib/analysis';
import { useEffect, useRef, useState } from 'react';
import { Pause, Play, Check } from 'lucide-react';
import { formatTime } from '../lib/content';
import './Confirmation.css';
import type { Activity, ReadingDetail, TeachingObject } from '../types';
import { Dialog, PageHeader, SectionHeading } from '../components/ui';
import { applyReview, reviewKey, type ReviewChoice, confirmationGroups, nonIndependentCharacters } from '../lib/characterCollection';

export function CharacterList({ title, characters, showEmpty = false }: { title: string; characters: string[]; showEmpty?: boolean }) {
  if (!characters.length && !showEmpty) return null;
  return <section className="report-section">
    <SectionHeading title={title + ' · ' + characters.length + ' 字'} />
    <div className="content-chips">{characters.map(character =>
      <span key={character} className="content-chip character">{character}</span>)}</div>
  </section>;
}

type Props = {
  activity: Activity;
  activities: Activity[];
  onBack: () => void;
  onConfirm?: (reviewed: Activity, added: string[]) => void;
  saving: boolean;
  onReanalyze: (targets:TeachingObject[],choice:PiChoice)=>void;
  dirtyRef: {current:boolean};
  onSaveMastery: (reviewed:Activity)=>void;
  onRestore?: ()=>void;
};

const labels = {passage:'短文', character: '生字', word: '词语', sentence: '句子'};
const han = /[\p{Unified_Ideograph}〇]/u;

const levels: {value:ReviewChoice; label:string; style:string}[] = [
  {value:'独立读出',label:'独立读出',style:'lit'},
  {value:'本次未独立读对',label:'待巩固',style:'practice'},
  {value:'未读出',label:'未读出',style:'unread'},
  {value:'待确认',label:'待确认',style:'unsure'},
];
function levelOf(decision:string) {
  return levels.find(l=>l.value===decision) ?? (['跟读','提示后读出'].includes(decision)?levels[1]:levels[3]);
}
type Selection = {key:string; ch:string; pos:number; context:string; decision:string; original:string};

function ReadingText({ detail, disabled, select }: {detail:ReadingDetail; disabled:boolean; select:(item:Selection)=>void}) {
  const group = detail.segment?.audio_group;
  if (!group) return null;
  const rows = new Map((detail.rows??[]).map(r=>[[r.unit_id,r.position,r.character].join('/'),r]));
  let unread = 0;
  let known = 0;
  let pending = 0;
  let questions = 0;
  const content = <div className={'reading-text ' + group.type}>
    {group.units.map(unit => {
      let pos = 0;
      return <span key={unit.id} className="reading-unit">
        {Array.from(unit.text).map((ch, i) => {
          if (!han.test(ch)) return <span className="punctuation" key={i}>{ch}</span>;
          const key = [unit.id, ++pos, ch].join('/');
          const row=rows.get(key);
          if (!row) return <span key={i} className="glyph">{ch}</span>;
          const level=levelOf(row.decision);
          if (level.style==='unsure') questions++;
          if (level.style==='lit') known++;
          if (level.style==='practice') pending++;
          if (level.style==='unread') unread++;
          const position=pos;
          return <button key={i} type="button" disabled={disabled}
            className={'glyph '+level.style+(row.userConfirmed?' adjusted':'')}
            aria-label={ch+'，第'+position+'字，'+level.label+'，修改掌握程度'}
            title={level.label+' · 点击修改掌握程度'}
            onClick={()=>select({key:reviewKey(detail.segment!.index,unit.id,position),ch,pos:position,
              context:Array.from(unit.text).slice(Math.max(0,i-6),i+7).join(''),
              decision:row.decision,original:row.originalDecision??row.decision})}>{ch}</button>;
        })}
      </span>;
    })}
  </div>;
  return <>{content}
    {known || pending || questions || unread ? <div className="reading-notes">
      <span>已认识 <strong>{known}</strong> 个字</span>
      <span aria-hidden="true" className="count-divider">·</span>
      <span className="needs-review">待巩固 <strong>{pending}</strong> 个字</span>
      {unread > 0 && <span className="unread-count">未读出 <strong>{unread}</strong> 个字</span>}
      {questions > 0 && <span className="uncertain-count">待确认 <strong>{questions}</strong> 个字</span>}
    </div> : <small>这段没有足够的认读依据</small>}
  </>;
}

export default function Confirmation({ activity, activities, onBack, onConfirm, saving, onReanalyze, onRestore, onSaveMastery, dirtyRef }: Props) {
  const [editing,setEditing]=useState(false);
  const [choices, setChoices] = useState<Record<string, ReviewChoice>>({});
  const reviewed = applyReview(activity, choices);
  const { all, added, existing } = confirmationGroups(reviewed, activities);
  const analysis = reviewed.analysis;
  const pi = analysis && 'independentCharacters' in analysis ? analysis.pi : undefined;
  const [selected,setSelected]=useState<Selection>();
  const changes=Object.keys(choices).length;
  useEffect(()=>{
    dirtyRef.current=changes>0;
    return ()=>{dirtyRef.current=false};
  },[changes,dirtyRef]);
  const choose=(key:string,value:ReviewChoice)=>{
    const next={...choices};
    if (activity.analysis && 'independentCharacters' in activity.analysis) {
      const original=activity.analysis.details?.flatMap(d=>(d.rows??[]).filter(row=>
        d.segment && row.unit_id && row.position && reviewKey(d.segment.index,row.unit_id,row.position)===key))[0];
      if (original && levelOf(original.decision).value===value) delete next[key];
      else next[key]=value;
    }
    setChoices(next);
    setSelected(undefined);
  };
  const details = analysis && 'independentCharacters' in analysis
    ? (analysis.details ?? []).filter(d => d.segment?.audio_group?.units.length) : [];
  const player = useRef<HTMLAudioElement>(null);
  const stopAt = useRef(0);
  const [url, setUrl] = useState('');
  const [playing, setPlaying] = useState<number>();
  const [error, setError] = useState('');
  useEffect(() => {
    if (!activity.audio) { setUrl(''); return; }
    const src = URL.createObjectURL(activity.audio);
    setUrl(src);
    return () => URL.revokeObjectURL(src);
  }, [activity.audio]);

  async function listen(segment: NonNullable<ReadingDetail['segment']>) {
    const audio = player.current;
    if (!audio) return;
    if (playing === segment.index) { audio.pause(); return; }
    setError('');
    stopAt.current = segment.end_ms / 1000;
    setPlaying(segment.index);
    try {
      audio.currentTime = segment.start_ms / 1000;
      await audio.play();
    } catch {
      if (stopAt.current === segment.end_ms / 1000) {
        setPlaying(undefined);
        setError('无法回听，请检查原录音是否仍在本机。');
      }
    }
  }

  return <div className="reading-review">
    <PageHeader title={onConfirm ? '确认识字结果' : '本次识字结果'} onBack={onBack} />
    <header className="reading-heading">
      <h1>这次读了什么？</h1>
      {!details.length && <p>这份记录没有分段明细</p>}
    </header>
    {pi && <ObjectEditor pi={pi} details={details} editing={editing} setEditing={setEditing}
      canPlay={!!activity.audio} disabled={saving || !!changes} onSubmit={(targets,choice)=>{player.current?.pause();onReanalyze(targets,choice)}}/>}
    {onRestore && <p className="pi-info">新结果确认前，档案保留原记录。确认后将替换这次录音的旧结果。 <button disabled={saving || !!changes} className="text-link" onClick={onRestore}>恢复原结果</button></p>}
    {pi && <section className="pi-info">
      <strong>Pi 原始分析 · {pi.calls} 次工具调用{pi.archive ? ' · 已匹配本机存档' : ' · 百炼转写'}</strong>
      {pi.model && <p>{piLabel(pi.model,pi.thinking)}</p>}
      <p>{pi.summary}</p>
      {pi.inlineChecks?.map((check,i)=><p key={i}>
        {check.startMs!=null && url && <button className="text-link" onClick={()=>listen({index:-1000000-i,
          start_ms:Math.max(0,check.startMs!-3200),end_ms:Math.min(activity.durationMs,check.startMs!+8500)})}>
          {playing===-1000000-i?'暂停':'回听'} {formatTime(check.startMs)} </button>}
        原文中的「{check.text}」 · {check.reason}
      </p>)}
      {pi.runId && <a href={'#/logs/'+pi.runId} target="_blank" rel="noreferrer">查看本次运行日志 ↗</a>}
      <details><summary>说话人和回听提示</summary><p>{pi.speakers}</p><p>{pi.review || '无额外提示'}</p></details>
    </section>}
    {url && <audio ref={player} src={url} preload="metadata" onPause={() => setPlaying(undefined)}
      onTimeUpdate={e => { if (e.currentTarget.currentTime >= stopAt.current) e.currentTarget.pause(); }}/>}
    {error && <p className="inline-error" role="alert">{error}</p>}
    {!details.length && <>
      <CharacterList title="本次独立读出" characters={all} showEmpty />
      <CharacterList title="待巩固" characters={nonIndependentCharacters(activity)} />
    </>}
    {!!details.length && <p className="mastery-hint">点击下方任一汉字，修改这次的掌握程度。只影响所选位置，原始分析会保留。</p>}
    {selected && <Dialog title={'修改「'+selected.ch+'」的掌握程度'} onClose={()=>setSelected(undefined)}
      actions={<button className="button quiet" onClick={()=>setSelected(undefined)}>取消</button>}>
      <p>「{selected.context}」 · 原文第 {selected.pos} 字</p>
      <p>原始判断为{levelOf(selected.original).label}。只有独立读出的字计入档案。</p>
      <div className="mastery-levels">
        {levels.map(level=><button key={level.value} aria-pressed={levelOf(selected.decision).value===level.value}
          onClick={()=>choose(selected.key,level.value)}>{level.label}</button>)}
      </div>
    </Dialog>}
    {details.map(d => {
      const segment = d.segment!;
      const group = segment.audio_group!;
      const current = playing === segment.index;
      const label = group.title?.trim();
      return <section key={segment.index}>
        <article className={'reading-row' + (current ? ' listening' : '')}>
          <div className="reading-meta">
            <h3>{String(segment.index).padStart(2,'0')} · {labels[group.sourceKind || group.type]}
              {label && <small className="reading-source">{label}</small>}
            </h3>
            <button type="button" disabled={!url} onClick={() => listen(segment)}
              aria-label={(current ? '暂停' : '回听') + '第' + segment.index + '段'}
              title={url ? '回听本段' : '未保存原录音'}>
              {current ? <Pause size={13} fill="currentColor"/> : <Play size={13} fill="currentColor"/>}
              {current ? '暂停' : '回听'}
              <span>{formatTime(segment.start_ms)} – {formatTime(segment.end_ms)}</span>
            </button>
          </div>
          <ReadingText detail={d} disabled={saving || editing} select={setSelected}/>
          {pi && <details className="pi-info pi-evidence">
            <summary>Pi 原始判断 · {group.units.length} {group.type==='character'?'个字':group.type==='word'?'个词':group.sourceKind==='passage'?'篇':'句'}，独立读出 {group.units.filter(u=>u.decision==='独立读出').length} 项</summary>
            {group.units.map((u, i) => {
              const at=u.startMs;
              const id=-(segment.index*10000+i);
              return <div key={u.id}><strong>{u.text} · {u.decision}</strong>
                {at!=null && url && <button className="text-link" onClick={()=>listen({index:id,start_ms:Math.max(0,at-1600),end_ms:Math.min(activity.durationMs,at+4200)})}>
                  {playing===id?'暂停':'回听'} {formatTime(at)}</button>}
                <p>{u.reason}</p></div>;
            })}
          </details>}
        </article>
      </section>;
    })}
    <footer className="reading-total">
      <div>
        <strong>本次独立读出 <b>{all.length}</b> 个不同的字</strong>
        {changes>0 && <p role="status">已修改 {changes} 处，尚未保存　<button className="text-link" disabled={saving} onClick={()=>setChoices({})}>撤销修改</button></p>}
        {onConfirm && <p>{!all.length ? '本次没有可加入识字档案的字，可以保存这次记录。'
          : !added.length ? '这些字都已在识字档案中，不会重复计数。'
          : existing.length ? `其中 ${existing.length} 个字已在档案中，另有 ${added.length} 个字将加入识字档案。`
          : '这些字将加入识字档案。'}</p>}
      </div>
      {!onConfirm && changes>0 && <button className="button primary" disabled={saving} onClick={()=>onSaveMastery(reviewed)}>
        <Check size={18}/>保存修改
      </button>}
      {onConfirm && <button className="button primary"  disabled={saving || editing} onClick={() => onConfirm(reviewed, added)}>
        <Check size={18}/>{saving ? '处理中…' : onRestore ? '确认替换本次记录' : all.length ? '加入识字档案' : '保存本次记录'}
      </button>}
    </footer>
  </div>;
}
