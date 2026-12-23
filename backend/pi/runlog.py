"""Private, append-only diagnostics for the local single-user Pi runner."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import time

LOGS = Path(__file__).resolve().parents[1] / 'split' / 'outputs' / 'pi-runs'
ID = re.compile('[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}')


def now():
    return datetime.now().astimezone().isoformat(timespec='milliseconds')


def visible(blocks):
    return ''.join(b['text'] for b in blocks if b.get('type') == 'text')


class Run:
    def __init__(self, token, filename, data, materials, recent, model='deepseek-flash', thinking='medium'):
        if not ID.fullmatch(token):
            raise ValueError('invalid ID')
        self.start = time.monotonic()
        self.folder = LOGS / token
        LOGS.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.folder.mkdir(mode=0o700)
        self.secret = ''
        self.stats = dict(id=token, model=model, thinking=thinking, started=now(), filename=Path(filename).name,
                          status='运行中', calls=0, turns=0, tokens=None)
        self.calls = {}
        self.events = self.folder / 'events.jsonl'
        self.events.touch(mode=0o600)
        self.save()
        self.write('接收录音', sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                   materials=materials, recentLessons=recent,
                   versions={f: hashlib.sha256((Path(__file__).parent/f).read_bytes()).hexdigest()
                             for f in ('engine.py','tools.ts','audio.py','library.py','speech.py')})

    def encode(self, value):
        s = json.dumps(value, ensure_ascii=False, allow_nan=False)
        if self.secret:
            s = s.replace(self.secret, '[已隐藏]')
        return re.sub(r'(?i)\b(?:sk-|bearer\s+)[a-z0-9_.-]+', '[已隐藏]', s)

    def save(self):
        temp = self.folder / 'summary.tmp'
        temp.touch(mode=0o600)
        temp.write_text(self.encode(self.stats), encoding='utf8')
        temp.replace(self.folder / 'summary.json')

    def write(self, label, **data):
        ms = round((time.monotonic()-self.start)*1000)
        event = dict(time=now(), ms=ms, label=label, data=data)
        with self.events.open('a', encoding='utf8') as stream:
            stream.write(self.encode(event)+'\n')
        self.stats['ms'] = ms

    def finish(self, status, **details):
        self.write(status, **details)
        self.stats['status'] = status
        self.save()

    def pi(self, event):
        kind = event.get('type')
        if kind in ('agent_start','turn_start','turn_end','agent_end','agent_settled','auto_retry_start','auto_retry_end'):
            self.write(kind, **{k:event[k] for k in ('attempt','maxAttempts','delayMs','success','errorMessage') if k in event})
        elif kind == 'tool_execution_start':
            call = event['toolCallId']
            args = event['args']
            action = args.get('action', '?')
            self.calls[call] = (action, time.monotonic())
            self.stats['calls'] += 1
            self.write('调用 '+str(action), id=call, tool=event.get('toolName'), args=args)
            self.save()
        elif kind == 'tool_execution_end':
            call = event['toolCallId']
            action, start = self.calls.pop(call, ('?',time.monotonic()))
            self.write(str(action)+(' 失败' if event.get('isError') else ' 返回'),
                       id=call, durationMs=event.get('durationMs',round((time.monotonic()-start)*1000)),
                       output=visible((event.get('result') or {}).get('content',[])))
        elif kind == 'message_end' and event['message']['role']=='assistant':
            m = event['message']
            usage = m.get('usage') or {}
            self.stats['turns'] += 1
            if isinstance(usage.get('totalTokens'),int):
                self.stats['tokens'] = (self.stats['tokens'] or 0)+usage['totalTokens']
            self.write('模型回复', model=m.get('model'), provider=m.get('provider'),
                       usage=usage, durationMs=m.get('durationMs'), responseId=m.get('responseId'),
                       stopReason=m.get('stopReason'), error=m.get('errorMessage'),
                       text=visible(m.get('content',[])),
                       tools=[{k:b.get(k) for k in ('id','name','arguments')}
                              for b in m.get('content',[]) if b.get('type')=='toolCall'])
            self.save()


def summary(path, jobs):
    info = json.loads(path.read_text(encoding='utf8'))
    if info['status']=='运行中' and info['id'] not in jobs:
        info['status']='中断或日志未写完'
    return info


def history(jobs):
    if not LOGS.exists():
        return []
    rows = [summary(p,jobs) for p in LOGS.glob('*/summary.json') if ID.fullmatch(p.parent.name)]
    return sorted(rows,key=lambda r:r['started'],reverse=True)


def read(token,jobs):
    if not ID.fullmatch(token):
        raise FileNotFoundError
    folder = LOGS/token
    info = summary(folder/'summary.json',jobs)
    events = []
    with (folder/'events.jsonl').open('rb') as stream:
        for line in stream:
            if line.endswith(b'\n'):
                events.append(json.loads(line))
    return dict(version=1, summary=info, events=events)
