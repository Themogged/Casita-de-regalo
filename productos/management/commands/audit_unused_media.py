from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from carrito.models import CarritoItem
from pedidos.models import PedidoItem
from productos.models import Producto, ProductoImagen, VideoElaboracion

RESPONSIVE_WIDTHS = (360, 720, 1080)
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


class Command(BaseCommand):
    help = "Audita archivos dentro de media que no están referenciados por catálogo, carritos ni pedidos."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            default=str(settings.MEDIA_ROOT),
            help="Ruta absoluta o relativa a BASE_DIR que se quiere auditar.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=80,
            help="Cantidad máxima de archivos huérfanos a listar.",
        )

    def handle(self, *args, **options):
        source_dir = Path(options["path"])
        if not source_dir.is_absolute():
            source_dir = Path(settings.BASE_DIR) / source_dir

        source_dir = source_dir.resolve()
        media_root = Path(settings.MEDIA_ROOT).resolve()

        if not source_dir.exists():
            raise CommandError(f"La ruta no existe: {source_dir}")

        try:
            source_dir.relative_to(media_root)
        except ValueError as exc:
            raise CommandError(
                "Por seguridad, la auditoría solo puede ejecutarse dentro de MEDIA_ROOT."
            ) from exc

        referenced = self._referenced_media_paths(media_root)
        scanned_files = [
            path
            for path in source_dir.rglob("*")
            if path.is_file() and not path.name.startswith(".")
        ]
        orphan_files = [path for path in scanned_files if path.resolve() not in referenced]

        self.stdout.write(f"Archivos revisados: {len(scanned_files)}")
        self.stdout.write(f"Archivos referenciados conocidos: {len(referenced)}")
        self.stdout.write(f"Posibles huérfanos: {len(orphan_files)}")

        for path in orphan_files[: max(0, options["limit"])]:
            self.stdout.write(f"- {path.relative_to(media_root).as_posix()}")

        if len(orphan_files) > options["limit"]:
            self.stdout.write(f'... {len(orphan_files) - options["limit"]} más no listados.')

        self.stdout.write(
            self.style.WARNING(
                "Este comando no borra archivos. Revisa manualmente antes de eliminar media."
            )
        )

    def _add_image_and_variants(self, referenced, path: Path):
        resolved = path.resolve()
        referenced.add(resolved)
        if resolved.suffix.lower() in IMAGE_SUFFIXES or resolved.suffix.lower() == ".webp":
            referenced.add(resolved.with_suffix(".webp"))
            for width in RESPONSIVE_WIDTHS:
                referenced.add(resolved.with_name(f"{resolved.stem}-{width}w.webp"))

    def _extract_relative_from_media_url(self, value: str):
        raw = str(value or "").strip()
        if not raw:
            return ""
        media_url = settings.MEDIA_URL
        if raw.startswith(media_url):
            return unquote(urlsplit(raw).path[len(media_url):]).lstrip("/")
        if raw.startswith("/"):
            return ""
        return raw.lstrip("/")

    def _referenced_media_paths(self, media_root: Path):
        referenced = set()

        for model, field_name in (
            (Producto, "imagen"),
            (ProductoImagen, "imagen"),
            (VideoElaboracion, "portada"),
            (CarritoItem, "imagen_cliente"),
        ):
            for value in model.objects.exclude(**{field_name: ""}).exclude(**{f"{field_name}__isnull": True}).values_list(field_name, flat=True):
                if value:
                    self._add_image_and_variants(referenced, media_root / value)

        for video_name in VideoElaboracion.objects.exclude(video="").values_list("video", flat=True):
            if not video_name:
                continue
            referenced.add((media_root / video_name).resolve())
            video_stem = PurePosixPath(video_name).stem
            generated_poster = media_root / "procesos" / "portadas" / f"{video_stem}.webp"
            self._add_image_and_variants(referenced, generated_poster)

        for personalization in PedidoItem.objects.values_list("personalizacion", flat=True):
            if not isinstance(personalization, dict):
                continue
            rel = self._extract_relative_from_media_url(personalization.get("imagen_cliente"))
            if rel:
                self._add_image_and_variants(referenced, media_root / rel)

        branding_dir = media_root / "branding"
        if branding_dir.is_dir():
            for path in branding_dir.rglob("*"):
                if path.is_file() and not path.name.startswith("."):
                    self._add_image_and_variants(referenced, path)

        return referenced
