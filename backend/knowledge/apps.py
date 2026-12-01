import logging
import os
import sys
import threading

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class KnowledgeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "knowledge"
    verbose_name = "Knowledge Desk"
    worker_started = False

    def ready(self):
        if KnowledgeConfig.worker_started or not _should_start_worker():
            return
        KnowledgeConfig.worker_started = True
        thread = threading.Thread(target=_summary_loop, name="summary-worker", daemon=True)
        thread.start()
        logger.info("summary worker started")


def _summary_loop() -> None:
    import time

    from django.db import close_old_connections
    from django.db.utils import InterfaceError, OperationalError

    from knowledge.services.processing import process_available

    while True:
        try:
            close_old_connections()
            process_available(limit=2)
        except (OperationalError, InterfaceError):
            close_old_connections()
            logger.warning("summary worker lost the database connection")
        except Exception:
            logger.exception("summary worker tick failed")
        time.sleep(2)


def _should_start_worker() -> bool:
    if os.environ.get("PAAI_DISABLE_WORKER") == "1":
        return False
    command = " ".join(sys.argv)
    if any(name in sys.argv for name in ("test", "migrate", "makemigrations", "shell", "process_jobs")):
        return False
    if "runserver" in sys.argv:
        # The autoreloader parent imports this app too. Only the serving process
        # should own the summary worker.
        return os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv
    return "gunicorn" in command
