from django.core.management.base import BaseCommand

from knowledge.services.processing import process_available


class Command(BaseCommand):
    help = "Process queued document summary jobs. Source text is not written to the log."

    def add_arguments(self, parser):
        parser.add_argument(
            "--once",
            action="store_true",
            help="Process the current queue and exit. This is the default.",
        )
        parser.add_argument(
            "--loop",
            action="store_true",
            help="Keep claiming jobs until interrupted.",
        )
        parser.add_argument("--interval", type=float, default=2.0)
        parser.add_argument("--limit", type=int, default=10)

    def handle(self, *args, **options):
        if options["loop"]:
            import time

            from django.db import connection
            from django.db.utils import InterfaceError, OperationalError

            self.stdout.write("Processing jobs. Stop with Ctrl+C.")
            while True:
                try:
                    count = process_available(limit=options["limit"])
                except (OperationalError, InterfaceError):
                    connection.close()
                    self.stdout.write("Database connection dropped. Reconnecting.")
                    time.sleep(max(options["interval"], 0.2))
                    continue
                if count:
                    self.stdout.write(f"Processed {count} job(s).")
                time.sleep(max(options["interval"], 0.2))
            return
        count = process_available(limit=options["limit"])
        self.stdout.write(f"Processed {count} job(s).")
