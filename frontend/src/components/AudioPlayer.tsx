import { useEffect, useRef, useState } from 'react';
import { Headphones, Pause, Play, RotateCcw } from 'lucide-react';
import type { Activity } from '../types';
import { formatTime } from '../lib/content';

export function AudioPlayer({ activity, seek, paused }: { activity: Activity; paused?: boolean; seek?: { timeMs: number; endMs: number; key: number } }) {
  const player = useRef<HTMLAudioElement>(null);
  const stopAt = useRef<number | null>(null);
  useEffect(() => { if (paused) player.current?.pause(); }, [paused]);
  const updatePosition = (audio: HTMLAudioElement) => {
    const time = audio.currentTime * 1000;
    if (stopAt.current !== null && time >= stopAt.current) {
      audio.pause();
      stopAt.current = null;
    }
    setPosition(time);
  };
  const [url, setUrl] = useState('');
  const [playing, setPlaying] = useState(false);
  const [position, setPosition] = useState(0);
  const [error, setError] = useState('');
  useEffect(() => {
    setPosition(0); setPlaying(false); setError('');
    if (!activity.audio) { setUrl(''); return; }
    const next = URL.createObjectURL(activity.audio);
    setUrl(next);
    return () => { URL.revokeObjectURL(next); };
  }, [activity.id, activity.audio]);
  useEffect(() => {
    const element = player.current;
    return () => { element?.pause(); };
  }, [url]);
  useEffect(() => {
    if (!seek || !player.current || !url) return;
    stopAt.current = seek.endMs;
    player.current.currentTime = seek.timeMs / 1000;
    player.current.play().catch(() => setError('已定位到这段互动，请点击播放。'));
  }, [seek, url]);
  const toggle = async () => {
    const audio = player.current;
    if (!audio || !url) return;
    stopAt.current = null;
    if (!audio.paused) audio.pause();
    else {
      if (audio.ended || audio.currentTime >= activity.durationMs / 1000) audio.currentTime = 0;
      try { await audio.play(); setError(''); } catch { setError('音频暂时无法播放，请点击重试。'); }
    }
  };
  return <div className="audio-card">
    <div className="audio-card-title"><Headphones size={16} /><strong>本次录音</strong><span>{activity.sample ? '示例' : activity.partial ? '中断后保留的片段' : activity.source === 'imported' ? '导入音频' : '浏览器录音'}</span></div>
    {url && <audio ref={player} src={url} preload="metadata" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} onTimeUpdate={event => updatePosition(event.currentTarget)} onError={() => { setPlaying(false); setError('音频暂时无法播放，请点击重试。'); }} />}
    <div className="player-row"><button className="play-button" disabled={!url} onClick={toggle} aria-label={playing ? '暂停录音' : '播放录音'}>{playing ? <Pause size={18} fill="currentColor" /> : <Play size={18} fill="currentColor" />}</button><div className="player-track"><input type="range" aria-label="音频进度" min={0} max={activity.durationMs} value={Math.min(position, activity.durationMs)} disabled={!url} onChange={event => { stopAt.current = null; const value = Number(event.target.value); setPosition(value); if (player.current) player.current.currentTime = value / 1000; }} style={{ '--progress': `${Math.min(position / activity.durationMs * 100, 100)}%` } as React.CSSProperties} /><div className="player-times"><span>{formatTime(position)}</span><span>{formatTime(activity.durationMs)}</span></div></div></div>
    {activity.sample ? <p className="audio-footnote">示例未附真实录音；录制或导入后可体验回听。</p> : <p className={`audio-footnote ${!activity.savedLocally ? 'danger-text' : ''}`}>{activity.savedLocally ? '录音已保存在此浏览器' : '仅暂存在当前页面，离开可能丢失'}</p>}
    {error && <div className="inline-error" role="alert">{error}<button className="text-link" onClick={() => { player.current?.load(); setError(''); }}><RotateCcw size={13} />重试播放</button></div>}
  </div>;
}
