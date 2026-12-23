"""./audio.py asr|pitch [起秒 止秒]，在本机解码，时间相对上传录音。"""
import json
import subprocess
import sys
from pathlib import Path
import numpy as np
from scripts.analyze_speaker_pitch import f0_track

p = Path('录音.wav')
start, end = map(float, sys.argv[2:4]) if len(sys.argv) == 4 else (0, None)
cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-ss', str(start), '-i', str(p)]
if end is not None:
    cmd.extend(['-t', str(end-start)])
pcm = subprocess.check_output(cmd + ['-f', 's16le', '-'], timeout=90)
x = np.frombuffer(pcm, dtype='<i2').astype('float32')

def pitch(y):
    f = f0_track(y.astype(float), 16000)
    return [len(f), *np.round(np.percentile(f, [25, 50, 75])).astype(int).tolist()] if len(f) else [0]

if sys.argv[1] == 'pitch':
    print('有声帧数,Q25,F0中位,Q75 (Hz)', pitch(x))
elif sys.argv[1] == 'asr':
    from faster_whisper import WhisperModel
    model = WhisperModel(json.loads(Path('whisper.json').read_text())['model'], device='cpu', cpu_threads=3, compute_type='int8', local_files_only=True)
    segments, _ = model.transcribe(x/32768, language='zh', word_timestamps=True, condition_on_previous_text=False)
    for s in segments:
        if len(x)>16000*150:
            print(round(s.start+start,2), round(s.end+start,2), s.text, pitch(x[round(s.start*16000):round(s.end*16000)]))
        else:
            for w in s.words:
                print(round(w.start+start,2), round(w.end+start,2), w.word, pitch(x[round(w.start*16000):round(w.end*16000)]))
