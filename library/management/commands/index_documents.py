import time

from django.core.management.base import BaseCommand
from django.db import InterfaceError, OperationalError, connection

from library.indexing import index_next


class Command(BaseCommand):
    help = "Prepare uploaded PDFs for semantic search."

    def handle(self, *args, **options):
        self.stdout.write("PDF indeksi ishga tushdi.")
        try:
            while True:
                try:
                    if not index_next():
                        time.sleep(1)
                except (OperationalError, InterfaceError):
                    self.stderr.write("PostgreSQL ulanishi uzildi. Qayta ulanish kutilmoqda.")
                    connection.close()
                    time.sleep(3)
        except KeyboardInterrupt:
            self.stdout.write("PDF indeksi to‘xtatildi.")
