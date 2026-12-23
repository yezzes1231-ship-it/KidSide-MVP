"""接口层：解析前端请求，完成鉴权与参数校验，再调用分析模块。

LocalApi 负责分发以下请求。
- /api/analysis：上传录音文件做完整分析
- /api/local-report/{id}：从临时文件恢复上次未完成的报告
"""
import asyncio
import json
import os
import re
import tempfile
import time
from urllib.parse import urlparse

import httpx
from fastapi import Request
from starlette.datastructures import UploadFile
from fastapi.responses import JSONResponse

from . import progress
from .pi import service as pi_service, runlog
from .pi.engine import AnalysisError, HAN
from .pipeline import recheck_pending
from .reading.pipeline import process_audio
from .materials import resolve_material

# 上传音频的字节数上限（128 MB，额外留出一点余量）
MAX_BYTES = 128 * 1024 ** 2 + 256 * 1024


def valid_targets(targets):
    """校验教学目标列表：必须是字符串列表，且数量、单条长度不超限。"""
    return isinstance(targets, list) and len(targets) <= 100 and all(isinstance(t, str) and len(t) <= 500 for t in targets)


class LocalApi:
    """请求分发器：校验来源与鉴权，把不同的接口请求路由到对应的分析逻辑。"""

    def __init__(self, read_key):
        self.read_key = read_key
        self.jobs = {}
        self.running = {}
        self.finished = {}
        self.cancelled = set()

    @staticmethod
    def _trusted_origin(origin_header, host_header):
        """只允许来自本机页面的请求。"""
        host = host_header or ''
        if not re.fullmatch(r'(127\.0\.0\.1|localhost)(:\d+)?', host):
            return False
        if not origin_header:
            return False
        parsed = urlparse(origin_header)
        # 开发代理可能改写 Host，允许 localhost 与 127.0.0.1 互相等价
        return parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1')

    async def dispatch(self, request):
        """根据请求路径分发处理。

        返回 None 表示不是本服务要处理的路径，由外层返回 404。
        """
        path = request.url.path
        recovery = re.fullmatch(r'/api/local-report/([0-9a-f-]{36})', path)
        logs = re.fullmatch(r'/api/runs(?:/([a-f0-9-]{36})(/materials)?)?', path)
        if not logs and not recovery and path not in ('/api/analysis', '/api/analysis-progress', '/api/analysis-cancel', '/api/recheck-pending'):
            return None

        def send(status, data):
            return JSONResponse(data, status_code=status, headers={'Cache-Control': 'no-store'})

        if request.method != 'POST':
            return send(405, {'error': '请从录音页面提交。'})

        origin_header = request.headers.get('origin')
        host_header = request.headers.get('host')
        if not self._trusted_origin(origin_header, host_header) or request.headers.get('x-local-analysis') != '1':
            return send(403, {'error': '请通过本机页面提交。'})

        if logs:
            try:
                if not logs[1]:
                    return send(200, await asyncio.to_thread(runlog.history, self.running))
                record = await asyncio.to_thread(runlog.read, logs[1], self.running)
                if logs[2]:
                    return send(200, next((e['data']['candidates'] for e in record['events']
                                           if e['label']=='教材匹配'), []))
                return send(200, record)
            except (OSError, ValueError):
                return send(404, {'error':'未找到运行日志。'})

        job_id = request.headers.get('x-analysis-id', '')
        if path == '/api/analysis-cancel':
            if not re.fullmatch(r'[0-9a-f-]{36}', job_id):
                return send(400, {'error': '无效的分析编号。'})
            if job_id not in self.cancelled:
                self.cancelled.add(job_id)
                asyncio.get_running_loop().call_later(600, self.cancelled.discard, job_id)
                task = self.running.get(job_id)
                if task and not task.done():
                    asyncio.get_running_loop().call_soon(task.cancel)
            task = self.running.get(job_id)
            if task:
                await asyncio.gather(asyncio.shield(task), return_exceptions=True)
            return send(200, {'stopped': True})

        if path == '/api/analysis-progress':
            job = self.jobs.get(job_id)
            snapshot = dict(job.snapshot) if job else {}
            if job and hasattr(job, 'started'):
                snapshot['seconds'] = int(time.monotonic()-job.started)
            return send(200, snapshot)

        if recovery:
            rec_file = os.path.join(tempfile.gettempdir(), 'zizai-report-recovery-' + str(os.getuid()),
                                    recovery.group(1) + '.json')
            try:
                with open(rec_file, 'r', encoding='utf-8') as f:
                    cached = json.load(f)
            except (OSError, json.JSONDecodeError):
                return send(404, {})
            if cached.get('audio') != request.headers.get('x-recording-digest'):
                return send(404, {})
            return send(200, {'targets': cached.get('targets'), 'note': cached.get('note'), 'result': cached.get('result')})

        if path == '/api/recheck-pending':
            digest = request.headers.get('x-recording-digest', '')
            if not re.fullmatch(r'[0-9a-f]{64}', digest):
                return send(400, {})
            try:
                if int(request.headers.get('content-length', '0')) > 4 * 1024 ** 2:
                    return send(413, {})
                result = await asyncio.to_thread(recheck_pending, await request.json(), digest)
            except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError):
                return send(400, {})
            return send(200, result) if result else send(404, {})

        engine = os.getenv('KIDSIDE_ANALYZER', 'pi')
        if engine not in ('pi', 'legacy'):
            return send(503, {'error': '请检查 KIDSIDE_ANALYZER 配置。'})
        key = self.read_key()
        if engine == 'legacy' and not key:
            return send(503, {'error': '尚未配置模型密钥。请在项目根目录的 .env.local 填入 DASHSCOPE_API_KEY，保存后再次提交。'})

        content_length = request.headers.get('content-length')
        if content_length and content_length.isdigit():
            if int(content_length) > MAX_BYTES:
                return send(413, {'error': '录音超过 128 MB。'})

        async def run():
            try:
                async with request.form() as form:
                    file = form.get('audio')
                    model = form.get('model', os.getenv('KIDSIDE_PI_MODEL', 'deepseek-flash'))
                    thinking = form.get('thinking', 'medium')
                    if model not in ('deepseek-flash','deepseek-v4-pro') or thinking not in ('medium','off'):
                        return send(400, {'error':'不支持的分析模型或思考模式。'})
                    note = form.get('note') or ''
                    targets = json.loads(form.get('targets') or '[]')
                    if not isinstance(note, str) or len(note) > 1000 or not isinstance(file, UploadFile) \
                            or not file.filename or not valid_targets(targets):
                        return send(400, {'error': '请检查录音与教学内容。'})
                    # Only an explicit revision is binding. Browser drafts and legacy targets stay local.
                    materials = json.loads(form.get('materials') or '[]')
                    if not isinstance(materials, list) or len(materials)>100:
                        return send(400, {'error':'请检查修订清单。'})
                    for item in materials:
                        if (not isinstance(item, dict) or set(item) != {'kind','text'} or
                                item['kind'] not in ('character','word','sentence','passage') or
                                not isinstance(item['text'],str) or len(item['text'])>5000 or
                                not HAN.search(item['text']) or
                                (item['kind']=='character' and not HAN.fullmatch(item['text']))):
                            return send(400, {'error':'修订清单包含无效对象。'})
                        item['text'] = item['text'].strip()
                    if len({item['text'] for item in materials})!=len(materials):
                        return send(400, {'error':'请合并重复的教学对象。'})
                    recent = json.loads(form.get('recentLessons') or '[]')
                    if not isinstance(recent, list) or len(recent)>100 or any(
                            not isinstance(x,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',x) for x in recent):
                        return send(400, {'error': '教材编号无效。'})
                    data = await file.read(128 * 1024 ** 2 + 1)
            except Exception:
                return send(400, {'error': '上传内容无效，请重新选择录音。'})
            if not data or len(data) > 128 * 1024 ** 2:
                return send(400, {'error': '请检查录音与教学内容。'})

            if engine == 'pi':
                return send(200, await pi_service.analyze(data, recent=recent, materials=materials,
                    model=model, thinking=thinking, token=job_id, filename=file.filename))

            # Explicit legacy mode only. Never retry a paid failure on a second engine.
            ext = os.path.splitext(file.filename)[1].lower() or '.m4a'
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(data)
                audio_path = tmp.name
            try:
                result = await asyncio.to_thread(
                    process_audio, audio_path, key, resolve_material, online=True, provider='deepseek')
            finally:
                try:
                    os.unlink(audio_path)
                except OSError:
                    pass
            return send(200, result)

        if job_id and not runlog.ID.fullmatch(job_id):
            return send(400, {'error':'无效的分析编号。'})
        if job_id in self.cancelled:
            return send(409, {'error': '已取消分析。'})
        if request.headers.get('x-resume') == '1':
            if job_id in self.running:
                return await asyncio.shield(self.running[job_id])
            if job_id in self.finished:
                return self.finished[job_id]
            return send(404, {'error':'任务已过期，录音仍在浏览器中，请重新分析。'})
        if job_id in self.running or job_id in self.finished:
            return send(409, {'error': '任务已提交。'})

        async def execute():
            job = progress.Progress()
            if engine == 'pi':
                job.started = time.monotonic()
            if job_id:
                self.jobs[job_id] = job
            token = progress.current.set(job)
            try:
                return await asyncio.wait_for(run(), timeout=3600)
            except asyncio.CancelledError:
                if job_id in self.cancelled:
                    return send(409, {'error': '已取消分析。'})
                raise
            except AnalysisError as error:
                return send(502, {'error': str(error)})
            except asyncio.TimeoutError:
                return send(502, {'error': '分析超时或已中断，请尝试较短的录音。'})
            except httpx.HTTPError:
                return send(502, {'error': '无法连接百炼，请检查网络后重试。'})
            except Exception as error:
                return send(502, {'error': '分析未能完成，请检查本机模型和服务配置。' if engine == 'pi' else str(error)})
            finally:
                progress.current.reset(token)
                self.jobs.pop(job_id, None)

        if not job_id:
            return await execute()
        def finished(task):
            self.running.pop(job_id, None)
            if engine == 'pi' and not task.cancelled() and not task.exception() and task.result().status_code==200:
                self.finished[job_id] = task.result()
                asyncio.get_running_loop().call_later(3600,self.finished.pop,job_id,None)

        task = self.running[job_id] = asyncio.create_task(execute())
        task.add_done_callback(finished)
        return await asyncio.shield(task)
