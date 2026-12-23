"""Adapter for the formal recording API. Keep per-run diagnostics on the local machine."""
import asyncio
import logging
import os
from uuid import uuid4

from .. import progress
from . import engine, runlog

logger = logging.getLogger(__name__)
slots = asyncio.Semaphore(2)


class Metrics:
    def __init__(self, run):
        self.run = run
        self.tokens = dict(input=0, cacheRead=0, output=0)
        self.requests = 0

    def pi(self, event):
        self.run.pi(event)
        message = event.get('message') or {}
        if event.get('type') == 'message_end' and message.get('role') == 'assistant':
            usage = message.get('usage') or {}
            for field in self.tokens:
                self.tokens[field] += usage.get(field) or 0

    def write(self, label, **fields):
        self.run.write(label, **fields)
        if label == '语音请求':
            self.requests += 1
        elif label == '教材匹配失败':
            logger.warning('Pi material lookup failed (%s)', fields['exception'])
        elif label == 'Pi 退出' and fields['returnCode']:
            logger.warning('Pi exit %s: %s', fields['returnCode'], fields['errorCodes'])


async def analyze(data, *, recent=(), materials=None, model=None, thinking='medium',
                  token='', filename='录音'):
    model = model or os.getenv('KIDSIDE_PI_MODEL', 'deepseek-flash')
    if model not in ('deepseek-flash', 'deepseek-v4-pro') or thinking not in ('off','medium'):
        raise engine.AnalysisError('不支持的模型或思考模式。')
    token = token or str(uuid4())
    try:
        run = runlog.Run(token, filename, data, materials or [], recent, model, thinking)
    except FileExistsError:
        raise engine.AnalysisError('分析编号已使用，请重新发起分析。') from None
    metrics = Metrics(run)

    def update(stage, message, calls=0):
        progress.stage(stage, message=message, calls=calls)
        run.write('进度', stage=stage, message=message, calls=calls)

    try:
        update('prepare', '正在准备录音')
        async with slots:
            result = await engine.analyze(data, materials or [], update, log=metrics, model=model,
                                          thinking=thinking, recent=recent)
        if 'pi' in result:
            result['pi'].update(model=model, thinking=thinking, usage=metrics.tokens,
                                runId=token, speechRequests=metrics.requests)
        run.finish('完成',result=result)
        return result
    except asyncio.CancelledError:
        run.finish('已取消')
        raise
    except Exception as error:
        run.finish('失败',error=str(error) if isinstance(error,engine.AnalysisError) else type(error).__name__)
        raise
