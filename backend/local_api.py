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
from urllib.parse import urlparse

import httpx
from fastapi import Request
from starlette.datastructures import UploadFile
from fastapi.responses import JSONResponse

from . import progress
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
        if not recovery and path not in ('/api/analysis', '/api/analysis-progress', '/api/recheck-pending'):
            return None

        def send(status, data):
            return JSONResponse(data, status_code=status, headers={'Cache-Control': 'no-store'})

        if request.method != 'POST':
            return send(405, {'error': '请从录音页面提交。'})

        origin_header = request.headers.get('origin')
        host_header = request.headers.get('host')
        if not self._trusted_origin(origin_header, host_header) or request.headers.get('x-local-analysis') != '1':
            return send(403, {'error': '请通过本机页面提交。'})

        job_id = request.headers.get('x-analysis-id', '')
        if path == '/api/analysis-progress':
            job = self.jobs.get(job_id)
            return send(200, job.snapshot if job else {})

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

        key = self.read_key()
        if not key:
            return send(503, {'error': '尚未配置模型密钥。请在项目根目录的 .env.local 填入 DASHSCOPE_API_KEY，保存后再次提交。'})

        content_length = request.headers.get('content-length')
        if content_length and content_length.isdigit():
            if int(content_length) > MAX_BYTES:
                return send(413, {'error': '录音超过 128 MB。'})

        async def run():
            try:
                async with request.form() as form:
                    file = form.get('audio')
                    note = form.get('note') or ''
                    targets = json.loads(form.get('targets') or '[]')
                    if not isinstance(note, str) or len(note) > 1000 or not isinstance(file, UploadFile) \
                            or not file.filename or not valid_targets(targets):
                        return send(400, {'error': '请检查录音与教学内容。'})
                    data = await file.read()
            except Exception:
                return send(400, {'error': '上传内容无效，请重新选择录音。'})
            if not data or len(data) > 128 * 1024 ** 2:
                return send(400, {'error': '请检查录音与教学内容。'})

            # 新管线：切分 → 逐段识别 → 汇总去重（联网检索教材）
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

        if job_id:
            if not re.fullmatch(r'[0-9a-f-]{36}', job_id):
                return send(400, {'error': '无效的分析编号。'})
            if job_id in self.jobs:
                return send(409, {'error': '这次分析已在进行中。'})
            self.jobs[job_id] = progress.Progress()
            token = progress.current.set(self.jobs[job_id])
        try:
            result = await asyncio.wait_for(run(), timeout=3600)
        except asyncio.TimeoutError:
            return send(502, {'error': '分析超时或已中断，请尝试较短的录音。'})
        except httpx.HTTPError:
            return send(502, {'error': '无法连接百炼，请检查网络后重试。'})
        except Exception as error:
            return send(502, {'error': str(error)})
        finally:
            if job_id:
                progress.current.reset(token)
                self.jobs.pop(job_id, None)
        return result
