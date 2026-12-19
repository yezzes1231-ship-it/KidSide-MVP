import { useEffect, useRef, useState } from 'react';
import { decodeDuration, MAX_AUDIO_BYTES, microphoneError, recordingMimeType } from '../lib/audio';
import { storage } from '../lib/storage';
import type { Activity, Capture } from '../types';

export type RecordingState = 'idle' | 'requesting' | 'recording' | 'finalizing';

export function useRecorder(onSaved: (activity: Activity) => void, onError: (message: string) => void) {
  const [state, setState] = useState<RecordingState>('idle');
  const [elapsed, setElapsed] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const generation = useRef(0);
  const started = useRef(0);
  const partial = useRef(false);
  const callbacks = useRef({ onSaved, onError });
  callbacks.current = { onSaved, onError };
  const finishRef = useRef<(partial?: boolean) => void>(() => {});
  const completion = useRef<Promise<boolean> | undefined>(undefined);
  const resolveCompletion = useRef<((saved: boolean) => void) | undefined>(undefined);

  const cancel = () => { generation.current++; setState('idle'); };

  const stop = (interrupted = false) => {
    const current = recorder.current;
    if (current?.state === 'recording') {
      partial.current ||= interrupted;
      setState('finalizing');
      current.stop();
      stream.current?.getTracks().forEach(track => track.stop());
    }
    return completion.current ?? Promise.resolve(false);
  };
  finishRef.current = stop;

  const start = async () => {
    if (recorder.current?.state === 'recording' || state === 'requesting' || state === 'finalizing') return;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      callbacks.current.onError('当前环境无法使用麦克风。请使用 localhost 或 HTTPS 地址，在支持录音的浏览器中打开；也可以导入已有音频。'); return;
    }
    const mimeType = recordingMimeType();
    if (!mimeType) { callbacks.current.onError('此浏览器不支持本版录音格式。请使用桌面 Chrome，或导入已有音频。'); return; }
    setState('requesting');
    const attempt = ++generation.current;
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (attempt !== generation.current) { media.getTracks().forEach(track => track.stop()); return; }
      stream.current = media;
      const current = new MediaRecorder(media, { mimeType });
      recorder.current = current;
      const capture: Capture = { id: crypto.randomUUID(), createdAt: '', timezone: Intl.DateTimeFormat().resolvedOptions().timeZone, mimeType, chunks: [] };
      let writeQueue = Promise.resolve();
      let writeFailed = false;
      let bytes = 0;
      partial.current = false;
      completion.current = new Promise(resolve => { resolveCompletion.current = resolve; });
      const persist = () => {
        const snapshot = { ...capture, chunks: [...capture.chunks] };
        writeQueue = writeQueue.then(async () => {
          if (writeFailed) return;
          try { await storage.saveCapture(snapshot); }
          catch { writeFailed = true; finishRef.current(true); }
        });
      };
      current.onstart = () => {
        capture.createdAt = new Date().toISOString();
        started.current = performance.now();
        setElapsed(0); setState('recording'); persist();
      };
      current.ondataavailable = event => {
        if (event.data.size > 0) {
          capture.chunks.push(event.data); bytes += event.data.size; persist();
          if (bytes >= MAX_AUDIO_BYTES) finishRef.current(true);
        }
      };
      current.onerror = () => finishRef.current(true);
      media.getAudioTracks().forEach(track => track.addEventListener('ended', () => finishRef.current(true), { once: true }));
      current.onstop = async () => {
        setState('finalizing');
        media.getTracks().forEach(track => track.stop());
        try {
          await writeQueue;
          const audio = new Blob(capture.chunks, { type: current.mimeType || mimeType });
          const durationMs = await decodeDuration(audio);
          let activity: Activity = {
            id: capture.id, createdAt: capture.createdAt, timezone: capture.timezone,
            recordingStartedAt: capture.createdAt, source: 'browser_recording',
            durationMs, partial: partial.current, audio, items: [], revision: 0,
            status: 'awaiting_content', savedLocally: true,
          };
          try {
            await storage.saveActivity(activity);
            // Remove temporary chunks only after committing the valid final file.
            await storage.completeCapture(capture.id).catch(() => {});
          } catch { activity = { ...activity, savedLocally: false }; }
          callbacks.current.onSaved(activity);
          resolveCompletion.current?.(true);
        } catch (error) {
          callbacks.current.onError(error instanceof Error ? error.message : '未能取得可播放的录音，请重新录制或导入音频。');
          resolveCompletion.current?.(false);
        } finally {
          recorder.current = null; stream.current = null; setState('idle');
        }
      };
      current.start(1000);
    } catch (error) {
      stream.current?.getTracks().forEach(track => track.stop());
      recorder.current = null; stream.current = null;
      if (attempt === generation.current) { setState('idle'); callbacks.current.onError(microphoneError(error)); }
    }
  };

  useEffect(() => {
    if (state !== 'recording') return;
    const timer = window.setInterval(() => setElapsed(performance.now() - started.current), 250);
    const hidden = () => { if (document.visibilityState === 'hidden') finishRef.current(true); };
    document.addEventListener('visibilitychange', hidden);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', hidden); };
  }, [state]);

  return { state, elapsed, start, stop, cancel };
}
