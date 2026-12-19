import { useCallback, useEffect, useRef, useState } from 'react';
import { BookOpen, CircleAlert, LoaderCircle } from 'lucide-react';
import AnalysisPreview from './pages/AnalysisPreview';
import WebHeader, { savedNickname } from './components/WebHeader';
import Home from './pages/Home';
import History from './pages/History';
import Materials from './pages/Materials';
import Record from './pages/Record';
import Content from './pages/Content';
import ActivityDetail from './pages/ActivityDetail';
import Report from './pages/Report';
import Guide from './pages/Guide';
import { Dialog, type DialogProps } from './components/ui';
import { sampleActivities, sampleReports } from './data/samples';
import { RevisionConflictError, storage } from './lib/storage';
import Confirmation from './pages/Confirmation';
import AnalysisProgress from './components/AnalysisProgress';
import { type Progress, analyzeRecording, withAnalysis } from './lib/analysis';
import { decodeDuration } from './lib/audio';
import { useRecorder } from './hooks/useRecorder';
import type { Activity } from './types';

const routeFromLocation = () => decodeURIComponent(location.hash.replace(/^#\/?/, '')) || 'home';
const sortActivities = (activities: Activity[]) => [...activities].sort((a, b) => b.createdAt.localeCompare(a.createdAt) || a.id.localeCompare(b.id));

async function restoreLocal() {
  const activities = await storage.activities();
  let recovered = 0;
  let incomplete = 0;
  for (const capture of await storage.captures()) {
    if (activities.some(activity => activity.id === capture.id)) { await storage.completeCapture(capture.id); continue; }
    if (!capture.chunks.length) { incomplete++; continue; }
    const audio = new Blob(capture.chunks, { type: capture.mimeType });
    try {
      const durationMs = await decodeDuration(audio);
      const activity: Activity = { id: capture.id, createdAt: capture.createdAt, timezone: capture.timezone, recordingStartedAt: capture.createdAt, source: 'browser_recording', durationMs, partial: true, audio, items: [], revision: 0, status: 'awaiting_content', savedLocally: true };
      await storage.saveActivity(activity);
      await storage.completeCapture(capture.id);
      activities.push(activity); recovered++;
    } catch { incomplete++; }
  }
  return { activities, recovered, incomplete };
}

export default function App() {
  const [route, setRoute] = useState(routeFromLocation);
  const routeRef = useRef(route); routeRef.current = route;
  const [activities, setActivities] = useState<Activity[]>(sampleActivities);
  const [loading, setLoading] = useState(true);
  const [progress, setProgress] = useState<Progress | null>(null);
  const analyzing = progress !== null;
  const [importing, setImporting] = useState(false);
  const [dialog, setDialog] = useState<Omit<DialogProps, 'onClose'> | null>(null);
  const [toast, setToast] = useState('');
  const [storageIssue, setStorageIssue] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [saving, setSaving] = useState(false);
  const restore = useRef<ReturnType<typeof restoreLocal> | null>(null);
  const closeDialog = () => setDialog(null);
  const commitRoute = useCallback((next: string, replace = false) => {
    if (replace) history.replaceState(null, '', `#/${next}`);
    else if (next !== routeRef.current) history.pushState(null, '', `#/${next}`);
    routeRef.current = next; setRoute(next); window.scrollTo({ top: 0, behavior: 'instant' });
  }, []);
  const upsert = (activity: Activity) => setActivities(previous => sortActivities([activity, ...previous.filter(item => item.id !== activity.id)]));
  const saveReading = async (current: Activity, next: Activity) => {
    try {
      await storage.saveDraft(next, current.revision);
      upsert(next);
      return true;
    } catch (error) {
      if (error instanceof RevisionConflictError) {
        upsert(error.latest);
        showError('这份记录在其他页面更新了，请核对最新结果。');
      } else {
        showError('保存失败，请检查浏览器的存储空间和权限后重试。');
      }
      return false;
    }
  };
  const analyze = async (current: Activity) => {
    if (analyzing || current.awaitingConfirmation) return;
    setProgress({stage: 'prepare'});
    try {
      const result = await analyzeRecording(current, setProgress);
      const next = withAnalysis(current, result);
      if (await saveReading(current, next) && next.awaitingConfirmation) {
        commitRoute('confirm/' + current.id, true);
      }
    } catch (error) {
      showError(error instanceof Error ? error.message : '分析失败，请重试。');
    } finally { setProgress(null); }
  };
  const confirm = async (current: Activity, added: string[]) => {
    if (saving || !current.awaitingConfirmation) return;
    setSaving(true);
    try {
      const next = { ...current, awaitingConfirmation: false, revision: current.revision + 1 };
      if (!await saveReading(current, next)) return;
      commitRoute('home', true);
      const preview = added.slice(0, 8).join('、') + (added.length > 8 ? '…' : '');
      setToast(added.length ? `本次新增 ${added.length} 个字：${preview}` : '本次共读已记录');
    } finally { setSaving(false); }
  };
  const showError = (message: string) => setDialog({ title: '这次还没准备好', icon: <CircleAlert size={30} strokeWidth={1.5} />, children: <p>{message}</p> });
  const recording = useRecorder(activity => { upsert(activity); commitRoute(`content/${activity.id}`, routeRef.current === 'record'); if (activity.partial) setToast('录音已结束，已保留可播放的片段'); }, showError);
  const recordingRef = useRef(recording); recordingRef.current = recording;

  useEffect(() => {
    let disposed = false;
    restore.current ??= restoreLocal();
    restore.current.then(({ activities: local, recovered, incomplete }) => {
      if (disposed) return;
      setActivities(sortActivities([...local, ...sampleActivities]));
      if (recovered) setToast(`已恢复 ${recovered} 段可播放的部分录音`);
      else if (incomplete) setToast('检测到未完成且无法解码的录音；此前已保存的记录仍可回听');
    }).catch(() => { if (!disposed) { setStorageIssue(true); setToast('本机存储暂不可用。新录音仅能暂存在当前页面。'); } }).finally(() => { if (!disposed) setLoading(false); });
    return () => { disposed = true; };
  }, []);

  useEffect(() => { if (!toast) return; const timer = setTimeout(() => setToast(''), 5500); return () => clearTimeout(timer); }, [toast]);

  const navigate = (next: string, fromHistory = false) => {
    if (saving) return;
    if (analyzing) { setToast('正在分析，请保持页面打开'); return; }
    if (next === routeRef.current) return;
    const currentRecording = recordingRef.current;
    if (currentRecording.state === 'finalizing' || importing) { setToast('正在检查并保存音频，请稍等片刻'); return; }
    if (currentRecording.state === 'requesting') currentRecording.cancel();
    if (currentRecording.state === 'recording') {
      setDialog({ title: '要结束这次录音吗？', children: <p>离开前会结束录音，并尝试保存当前片段。保存完成后再前往下一页。</p>, actions: <><button className="button primary" onClick={async () => { closeDialog(); const saved = await currentRecording.stop(true); if (saved) commitRoute(next, fromHistory); }}>结束并保存后离开</button><button className="button quiet" onClick={closeDialog}>继续录音</button></> }); return;
    }
    commitRoute(next, fromHistory);
  };
  const navigateRef = useRef(navigate); navigateRef.current = navigate;

  useEffect(() => {
    const pop = () => { const next = routeFromLocation(); history.replaceState(null, '', `#/${routeRef.current}`); navigateRef.current(next, true); };
    const leaving = (event: BeforeUnloadEvent) => {
      if (recordingRef.current.state !== 'idle' || analyzing || saving || activities.some(activity => !activity.sample && !activity.savedLocally)) { event.preventDefault(); event.returnValue = ''; }
    };
    window.addEventListener('popstate', pop); window.addEventListener('beforeunload', leaving);
    return () => { window.removeEventListener('popstate', pop); window.removeEventListener('beforeunload', leaving); };
  }, [activities, analyzing, saving]);

  const begin = () => { if (loading || importing) return; commitRoute('record'); void recording.start(); };
  const importAudio = async (file?: File) => {
    if (!file) return;
    setImporting(true);
    try {
      const durationMs = await decodeDuration(file);
      let activity: Activity = { id: crypto.randomUUID(), createdAt: new Date().toISOString(), timezone: Intl.DateTimeFormat().resolvedOptions().timeZone, recordingStartedAt: null, source: 'imported', durationMs, partial: false, audio: file, fileName: file.name, items: [], revision: 0, status: 'awaiting_content', savedLocally: true };
      try { await storage.saveActivity(activity); } catch { activity = { ...activity, savedLocally: false }; }
      upsert(activity); commitRoute(`content/${activity.id}`);
    } catch (error) { showError(error instanceof Error ? error.message : '无法导入这份音频，请换一个文件重试。'); }
    finally { setImporting(false); if (fileInput.current) fileInput.current.value = ''; }
  };

  const [page, activityId] = route.split('/');
  const activity = activities.find(item => item.id === activityId);
  useEffect(() => {
    if (!activity?.audio || activity.sample) return;
    const pending = (page === 'confirm' || page === 'activity') && activity.awaitingConfirmation &&
      activity.analysis && 'independentCharacters' in activity.analysis &&
      ((activity.analysis.decisionVersion === '5.1-experiment' && location.port === '5175') ||
       (!activity.analysis.nonIndependentCharacters && activity.analysis.details?.some(d => d.kind === 'word')) ||
       ((activity.analysis.sentenceReviewVersion ?? 0) < 3 && activity.analysis.details?.some(d => d.kind === 'sentence' && d.rows?.length))) &&
      ['localhost', '127.0.0.1'].includes(location.hostname);
    if (!pending && ((page !== 'report' && page !== 'analysis') ||
        (activity.analysis && !('reason' in activity.analysis)))) return;
    const recording = activity.audio;
    let disposed = false;
    async function restoreReport(current: Activity) {
      const bytes = await crypto.subtle.digest('SHA-256', await recording.arrayBuffer());
      const digest = Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, '0')).join('');
      if (disposed) return;
      if (pending) {
        // 仅复核当前打开的旧待确认记录。原录音留在浏览器，确认前只更新内存。
        const response = await fetch('/api/recheck-pending', {
          method: 'POST', headers: {'Content-Type': 'application/json', 'X-Local-Analysis': '1', 'X-Recording-Digest': digest},
          body: JSON.stringify(current.analysis),
        });
        if (!response.ok || disposed) return;
        const analysis = await response.json();
        if (!disposed && analysis.decisionVersion === '5.1-experiment') return;
        if (!disposed && Array.isArray(analysis.independentCharacters) && Array.isArray(analysis.nonIndependentCharacters)) {
          upsert({...current, analysis});
        }
        return;
      }
      const response = await fetch('/api/local-report/' + current.id, { method: 'POST', headers: {
        'X-Local-Analysis': '1', 'X-Recording-Digest': digest,
      } });
      if (!response.ok || disposed) return;
      const cached = await response.json();
      if (disposed || cached.note !== (current.input?.note ?? '') ||
          JSON.stringify(cached.targets) !== JSON.stringify(current.items.map(item => item.text))) return;
      if (!cached.result?.report) return;
      const next = withAnalysis(current, cached.result);
      await storage.saveDraft(next, current.revision);
      if (!disposed) upsert(next);
    }
    restoreReport(activity).catch(error => {
      if (!disposed && error instanceof RevisionConflictError) upsert(error.latest);
    });
    return () => { disposed = true; };
  }, [page, activity]);
  const [nickname, setNickname] = useState(savedNickname);
  const renderPage = () => {
    if (loading) return <div className="loading-state"><BookOpen size={35} strokeWidth={1.3} /><p>正在读取识字记录…</p><LoaderCircle className="spin" size={19} /></div>;
    if (page === 'home') return <Home nickname={nickname} activities={activities} navigate={navigate} onRecord={begin} onImport={() => fileInput.current?.click()} busy={importing} />;
    if (page === 'history') return <History nickname={nickname} activities={activities} navigate={navigate} />;
    if (page === 'materials') return <Materials />;
    if (page === 'record') return <Record previewHints={activityId === 'demo'} state={recording.state} elapsed={recording.elapsed} onBack={() => navigate('home')} onStart={() => void recording.start()} onStop={() => void recording.stop()} onCancel={() => { recording.cancel(); commitRoute('home'); }} />;
    if (page === 'guide') return <Guide navigate={navigate} />;
    if (activity && page === 'activity' && (activity.sample || !activity.savedLocally)) return <ActivityDetail activity={activity} navigate={navigate} retrySave={async () => { try { const next = { ...activity, savedLocally: true }; await storage.saveActivity(next); upsert(next); setToast('本次录音和内容已成功保存在本机'); } catch { showError('本机保存仍未成功，请检查浏览器站点存储空间与设置后重试。'); } }} />;
    if (activity && !activity.sample && ['activity', 'content', 'confirm', 'report', 'analysis'].includes(page)) {
      if (activity.analysis && ('report' in activity.analysis || 'independentCharacters' in activity.analysis)) {
        if (activity.awaitingConfirmation) return <Confirmation key={activity.id} activity={activity} activities={activities}
          onBack={() => navigate('history')} onConfirm={(reviewed, added) => void confirm(reviewed, added)} saving={saving} />;
        if ('independentCharacters' in activity.analysis) return <Confirmation activity={activity}
          activities={activities} onBack={() => navigate('history')} saving={false} />;
        if ('report' in activity.analysis) return <AnalysisPreview key={activity.id} activity={activity} data={activity.analysis.report} navigate={navigate} />;
      }
      return <Content key={activity.id} activity={activity} onBack={() => navigate('home')}
        busy={analyzing} onSubmit={() => void analyze(activity)} />;
    }
    if (activity && page === 'report' && activity.status === 'published' && activity.reportId && sampleReports[activity.reportId]) return <Report key={activity.id} activity={activity} report={sampleReports[activity.reportId]} navigate={navigate} />;
    return <div className="empty-state not-found"><BookOpen size={35} strokeWidth={1.3} /><h1>这份记录暂时找不到</h1><p>可能保存在另一个浏览器，或报告尚未发布。</p><button className="button primary" onClick={() => commitRoute('history', true)}>返回识字档案</button></div>;
  };

  return <>
    <WebHeader page={page} nickname={nickname} onNameChange={setNickname} navigate={navigate} />
    <div className="app-shell">
      <main key={page === 'content' ? route : page} id="main-content">
        {storageIssue && page === 'home' && <p className="storage-banner" role="alert">本机存储不可用，录音暂不能可靠保存。</p>}
        {renderPage()}
      </main>
    </div>
    <input ref={fileInput} className="visually-hidden" type="file" accept="audio/webm,audio/mp4,audio/mpeg,audio/wav,.webm,.m4a,.mp3,.wav" aria-label="导入识字录音" onChange={event => void importAudio(event.target.files?.[0])} />{toast && <div className="toast" role="status">{toast}</div>}{dialog && <Dialog {...dialog} onClose={closeDialog} />}{progress ? <AnalysisProgress progress={progress} /> : importing && <div className="import-overlay" role="status"><LoaderCircle className="spin" size={22} /><span>正在检查并保存音频…</span></div>}</>;
}
