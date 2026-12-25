from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Count
from django.utils import timezone

from carrito.models import Carrito


class Command(BaseCommand):
    help = "Elimina carritos anónimos vacíos antiguos."

    def add_arguments(self, parser):
        parser.add_argument(
            "--days",
            type=int,
            default=14,
            help="Antigüedad mínima en días para eliminar carritos vacíos (default: 14).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Solo muestra cuántos registros se eliminarían.",
        )

    def handle(self, *args, **options):
        days = max(0, options["days"])
        cutoff = timezone.now() - timedelta(days=days)
        qs = (
            Carrito.objects.filter(usuario__isnull=True, actualizado__lte=cutoff)
            .annotate(item_count=Count("items"))
            .filter(item_count=0)
        )
        total = qs.count()
        if options["dry_run"]:
            self.stdout.write(f"Se eliminarían {total} carrito(s) anónimo(s) vacío(s).")
            return
        deleted, _ = qs.delete()
        self.stdout.write(self.style.SUCCESS(f"Eliminados {deleted} carrito(s) anónimo(s) vacío(s)."))
