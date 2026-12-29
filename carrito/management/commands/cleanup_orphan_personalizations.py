from pathlib import Path
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand

from carrito.models import CarritoItem
from pedidos.models import PedidoItem


class Command(BaseCommand):
    help = "Detecta o elimina imágenes huérfanas en media/personalizaciones/."

    def add_arguments(self, parser):
        parser.add_argument(
            "--delete",
            action="store_true",
            help="Elimina definitivamente los archivos huérfanos (sin este flag solo informa).",
        )

    def handle(self, *args, **options):
        media_root = Path(settings.MEDIA_ROOT).resolve()
        target_dir = (media_root / "personalizaciones").resolve()
        if not target_dir.is_dir():
            self.stdout.write("No existe media/personalizaciones/.")
            return

        referenced = set()
        for value in CarritoItem.objects.exclude(imagen_cliente="").exclude(imagen_cliente__isnull=True).values_list("imagen_cliente", flat=True):
            referenced.add((media_root / value).resolve())

        for personalization in PedidoItem.objects.values_list("personalizacion", flat=True):
            if not isinstance(personalization, dict):
                continue
            raw = str(personalization.get("imagen_cliente") or "").strip()
            if not raw:
                continue
            media_url = settings.MEDIA_URL
            rel = unquote(urlsplit(raw).path[len(media_url):]).lstrip("/") if raw.startswith(media_url) else raw.lstrip("/")
            if rel:
                referenced.add((media_root / rel).resolve())

        disk_files = [p for p in target_dir.iterdir() if p.is_file() and not p.name.startswith(".")]
        orphans = [p for p in disk_files if p.resolve() not in referenced]

        self.stdout.write(f"Archivos en personalizaciones: {len(disk_files)} | Huérfanos: {len(orphans)}")
        for path in orphans:
            if options["delete"]:
                path.unlink(missing_ok=True)
                self.stdout.write(f"- Eliminado: {path.name}")
            else:
                self.stdout.write(f"- Huérfano: {path.name}")

        if orphans and not options["delete"]:
            self.stdout.write(self.style.WARNING("Usa --delete para eliminarlos definitivamente."))
