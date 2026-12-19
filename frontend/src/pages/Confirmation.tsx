import { useEffect, useRef, useState } from 'react';
import { Pause, Play, Check } from 'lucide-react';
import { formatTime } from '../lib/content';
import './Confirmation.css';
import type { Activity, ReadingDetail } from '../types';
import { PageHeader, SectionHeading } from '../components/ui';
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
};

const labels = {character: '生字', word: '词语', sentence: '句子'};
const han = /[\p{Unified_Ideograph}〇]/u;

function ReadingText({ detail }: { detail: ReadingDetail }) {
  const group = detail.segment?.audio_group;
  if (!group) return null;
  // 每个着色字位计一次，只有整份报告的入档统计按汉字去重。
  const lit = new Set<string>();
  const uncertain = new Set<string>();
  const assisted = new Set<string>();
  for (const row of detail.rows ?? []) {
    if (!row.unit_id || !row.position || !row.character) continue;
    const key = [row.unit_id, row.position, row.character].join('/');
    if (row.decision === '独立读出') lit.add(key);
    else if (row.decision === '待确认') uncertain.add(key);
    else if (['跟读', '提示后读出', '本次未独立读对'].includes(row.decision)) assisted.add(key);
  }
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
          const active = lit.has(key);
          const review = assisted.has(key) && !active;
          const unsure = !active && !review && uncertain.has(key);
          if (unsure) questions++;
          if (active) known++;
          if (review) pending++;
          return <span key={i} className={active ? 'glyph lit' : review ? 'glyph practice' : unsure ? 'glyph unsure' : 'glyph'}
            title={active ? '已认识' : review ? '待巩固' : unsure ? '待确认' : '暂无足够依据'}>{ch}</span>;
        })}
      </span>;
    })}
  </div>;
  return <>{content}
    {known || pending || questions ? <div className="reading-notes">
      <span>已认识 <strong>{known}</strong> 个字</span>
      <span aria-hidden="true" className="count-divider">·</span>
      <span className="needs-review">待巩固 <strong>{pending}</strong> 个字</span>
      {questions > 0 && <span className="uncertain-count">待确认 <strong>{questions}</strong> 个字</span>}
    </div> : <small>这段没有足够的认读依据</small>}
  </>;
}

export default function Confirmation({ activity, activities, onBack, onConfirm, saving }: Props) {
  const [choices, setChoices] = useState<Record<string, ReviewChoice>>({});
  const reviewed = applyReview(activity, choices);
  const { all, added, existing } = confirmationGroups(reviewed, activities);
  const analysis = reviewed.analysis;
  const original = activity.analysis && 'independentCharacters' in activity.analysis ? activity.analysis.details : [];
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
    {url && <audio ref={player} src={url} preload="metadata" onPause={() => setPlaying(undefined)}
      onTimeUpdate={e => { if (e.currentTarget.currentTime >= stopAt.current) e.currentTarget.pause(); }}/>}
    {error && <p className="inline-error" role="alert">{error}</p>}
    {!details.length && <>
      <CharacterList title="本次独立读出" characters={all} showEmpty />
      <CharacterList title="待巩固" characters={nonIndependentCharacters(activity)} />
    </>}
    {details.map(d => {
      const segment = d.segment!;
      const group = segment.audio_group!;
      const current = playing === segment.index;
      const label = group.title?.trim();
      return <section key={segment.index}>
        <article className={'reading-row' + (current ? ' listening' : '')}>
          <div className="reading-meta">
            <h3>{String(segment.index).padStart(2,'0')} · {labels[group.type]}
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
          <ReadingText detail={d}/>
          {onConfirm && original?.find(item => item.segment?.index === segment.index)?.rows?.map(row => {
            if (row.decision !== '待确认' || !row.unit_id || !row.position || !row.character) return null;
            const key = reviewKey(segment.index, row.unit_id, row.position);
            const unit = group.units.find(u => u.id === row.unit_id);
            const label = unit && unit.text !== row.character
              ? `「${unit.text}」第 ${row.position} 字 · ${row.character}` : row.character;
            return <label className="review-choice" key={key}>
              <span>{label}</span>
              <select disabled={saving} value={choices[key] ?? ''} onChange={event => {
                const next = {...choices};
                if (event.target.value) next[key] = event.target.value as ReviewChoice;
                else delete next[key];
                setChoices(next);
              }}>
                <option value="">待确认（暂不入档）</option>
                <option value="独立读出">独立读出</option>
                <option value="本次未独立读对">待巩固</option>
              </select>
            </label>;
          })}
        </article>
      </section>;
    })}
    <footer className="reading-total">
      <div>
        <strong>本次独立读出 <b>{all.length}</b> 个不同的字</strong>
        {onConfirm && <p>{!all.length ? '本次没有可加入识字档案的字，可以保存这次记录。'
          : !added.length ? '这些字都已在识字档案中，不会重复计数。'
          : existing.length ? `其中 ${existing.length} 个字已在档案中，另有 ${added.length} 个字将加入识字档案。`
          : '这些字将加入识字档案。'}</p>}
      </div>
      {onConfirm && <button className="button primary" disabled={saving} onClick={() => onConfirm(reviewed, added)}>
        <Check size={18}/>{saving ? '正在保存…' : all.length ? '加入识字档案' : '保存本次记录'}
      </button>}
    </footer>
  </div>;
}
