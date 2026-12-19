"""每个请求只保留最新的步骤和计数，asyncio.to_thread 会继承当前上下文。"""
from contextvars import ContextVar


class Progress:
    def __init__(self):
        self.snapshot = {"stage": "prepare"}


current = ContextVar("analysis_progress", default=None)


def stage(name, **fields):
    job = current.get()
    if job is not None:
        job.snapshot = {"stage": name, **fields}


def reading_step(step, **fields):
    job = current.get()
    if job is not None and job.snapshot["stage"] == "reading":
        job.snapshot = {**job.snapshot, "step": step, **fields}
