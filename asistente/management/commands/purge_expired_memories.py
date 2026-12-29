from django.core.management.base import BaseCommand
from django.utils import timezone

from asistente.models import AssistantMemory


class Command(BaseCommand):
    help = "Elimina recuerdos del asistente cuya fecha de expiración ya venció."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Solo muestra cuántos recuerdos se eliminarían.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        qs = AssistantMemory.objects.filter(expires_at__lte=now)
        total = qs.count()
        if options["dry_run"]:
            self.stdout.write(f"Se eliminarían {total} recuerdo(s) vencido(s).")
            return
        deleted, _ = qs.delete()
        self.stdout.write(self.style.SUCCESS(f"Eliminados {deleted} recuerdo(s) vencido(s)."))
