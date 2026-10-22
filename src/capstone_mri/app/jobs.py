"""One supervised child process, persistent statuses, bounded resource usage."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid
from ..experiments.engine import atomic_json


class Jobs:
    def __init__(self, root, budget=2 * 1024**3):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.budget = budget
        self.lock = threading.Lock()
        self.process = None
        self.active = None
        self.watchers = []
        # A previous server crash must not leave a permanently running status.
        for p in self.root.glob('*/status.json'):
            status = json.loads(p.read_text())
            if status.get('status') in ('queued', 'running'):
                atomic_json(p, {'status': 'failed', 'error': 'Service stopped before completion'})

    def folder(self, job_id):
        if not job_id or any(c not in '0123456789abcdef-' for c in job_id):
            raise ValueError('Invalid job ID')
        path = self.root / job_id
        if not path.is_dir():
            raise ValueError('Unknown job')
        return path

    def status(self, job_id):
        p = self.folder(job_id)
        result = json.loads((p / 'status.json').read_text())
        if (p / 'progress.json').exists():
            result['progress'] = json.loads((p / 'progress.json').read_text())
        return {'id': job_id, **result}

    def start(self, kind, payload):
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                raise ValueError('Another job is active; cancel it or wait')
            job_id = str(uuid.uuid4())
            p = self.root / job_id
            p.mkdir()
            atomic_json(p / 'request.json', {'kind': kind, 'payload': payload})
            atomic_json(p / 'status.json', {'status': 'running', 'kind': kind})
            log = (p / 'worker.log').open('w')
            self.process = subprocess.Popen([sys.executable, '-m', 'capstone_mri.app.worker', str(p), str(self.budget)], stdout=log, stderr=subprocess.STDOUT, env=os.environ.copy())
            log.close()
            self.active = job_id
            watcher = threading.Thread(target=self._watch, args=(job_id, self.process), daemon=True)
            self.watchers.append(watcher)
            watcher.start()
            return {'id': job_id, 'status': 'running'}

    def _watch(self, job_id, proc):
        import psutil
        p = self.folder(job_id)
        cancel_time = None
        failure = None
        while proc.poll() is None:
            try:
                me = psutil.Process()
                rss = me.memory_info().rss + psutil.Process(proc.pid).memory_info().rss
                if rss > self.budget:
                    failure = 'Application memory budget exceeded'
                    proc.terminate()
                if (p / 'cancel').exists():
                    cancel_time = cancel_time or time.monotonic()
                    if time.monotonic() - cancel_time > 2:
                        proc.terminate()
                if failure or (cancel_time and time.monotonic() - cancel_time > 4):
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
            except psutil.NoSuchProcess:
                pass
            time.sleep(.1)
        proc.wait()
        state = json.loads((p / 'status.json').read_text())
        if failure or state.get('status') == 'running':
            atomic_json(p / 'status.json', {'status': 'cancelled' if cancel_time else 'failed', 'error': failure or 'Worker exited; see log'})

    def cancel(self, job_id):
        p = self.folder(job_id)
        if self.status(job_id)['status'] == 'running':
            (p / 'cancel').touch()
        return self.status(job_id)

    def close(self):
        if self.process and self.process.poll() is None:
            self.cancel(self.active)
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.kill()

        for watcher in self.watchers:
            watcher.join(timeout=5)
