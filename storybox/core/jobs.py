"""Фоновые задачи (скачивание, монтаж, публикация) с прогрессом.

progress: 0..100, или -1 — «идёт, но сколько осталось неизвестно» (крутящаяся полоска).
"""
import threading
import time
import traceback
import uuid

from .config import UserError

_jobs = {}
_lock = threading.Lock()


class Job:
    def __init__(self, kind, title):
        self.id = uuid.uuid4().hex[:10]
        self.kind = kind
        self.title = title
        self.status = "running"
        self.progress = -1.0
        self.message = "Начинаю..."
        self.result = None
        self.error = None
        self.data = {}  # живые подробности, например список ссылок автопилота
        self.created = time.time()

    def __call__(self, progress=None, message=None):
        if progress is not None:
            self.progress = -1.0 if progress < 0 else max(0.0, min(100.0, float(progress)))
        if message is not None:
            self.message = message

    def as_dict(self):
        return {k: getattr(self, k) for k in
                ("id", "kind", "title", "status", "progress", "message", "result", "error", "data", "created")}


def sub(progress, lo, hi, prefix=""):
    """Часть общего прогресса: 0..100 внутри шага превращается в lo..hi."""
    def f(p=None, m=None):
        if p is not None and p >= 0:
            p = lo + (hi - lo) * min(100.0, p) / 100
        progress(p, (prefix + m) if m is not None else None)
    return f


def noop(progress=None, message=None):
    pass


def start(kind, title, fn, *args, **kwargs):
    job = Job(kind, title)
    with _lock:
        _jobs[job.id] = job
        for old in sorted(_jobs.values(), key=lambda j: j.created)[:-60]:
            if old.status != "running":
                _jobs.pop(old.id, None)

    def run():
        try:
            job.result = fn(job, *args, **kwargs)
            job.status = "done"
            job.progress = 100
            job.message = "Готово"
        except UserError as e:
            job.status = "error"
            job.error = str(e)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            job.status = "error"
            job.error = f"{type(e).__name__}: {e}"

    threading.Thread(target=run, daemon=True).start()
    return job.id


def get(job_id):
    job = _jobs.get(job_id)
    return job.as_dict() if job else None


def recent():
    with _lock:
        return [j.as_dict() for j in sorted(_jobs.values(), key=lambda j: -j.created)]
