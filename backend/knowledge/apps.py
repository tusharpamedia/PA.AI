import os
import subprocess
import sys
from pathlib import Path

from django.apps import AppConfig


class KnowledgeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "knowledge"
    verbose_name = "Knowledge Desk"
    worker = None

    def ready(self):
        if not _should_start_worker() or _worker_running() or _other_worker_process():
            return
        backend = Path(__file__).resolve().parent.parent
        process = subprocess.Popen(
            [sys.executable, "manage.py", "process_jobs", "--loop"],
            cwd=backend,
        )
        KnowledgeConfig.worker = process


def _should_start_worker() -> bool:
    if os.environ.get("PAAI_DISABLE_WORKER") == "1":
        return False
    if "runserver" not in sys.argv:
        return False
    # The autoreloader parent imports this app too. Only the serving process
    # should own the summary worker.
    if os.environ.get("RUN_MAIN") != "true" and "--noreload" not in sys.argv:
        return False
    return True


def _other_worker_process() -> bool:
    """A parse already running in another process must be left alone."""
    try:
        output = subprocess.check_output(["pgrep", "-f", "manage.py process_jobs"], text=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return any(part.isdigit() for part in output.split())


def _worker_running() -> bool:
    process = KnowledgeConfig.worker
    return process is not None and process.poll() is None
