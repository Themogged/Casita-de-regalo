from django.core.cache import cache
from django.db.backends.signals import connection_created
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .context_processors import ASSISTANT_CATALOG_CACHE_KEY, CATEGORIES_MENU_CACHE_KEY
from .models import Categoria, Producto, VideoElaboracion

MISSING_VIDEOS_CACHE_KEY = "admin:videos:missing-files-count"


def invalidate_catalog_caches():
    cache.delete(CATEGORIES_MENU_CACHE_KEY)
    cache.delete(ASSISTANT_CATALOG_CACHE_KEY)
    from tienda_regalos.seo_views import clear_sitemap_cache

    clear_sitemap_cache()


@receiver([post_save, post_delete], sender=Categoria)
@receiver([post_save, post_delete], sender=Producto)
def clear_categories_menu_cache(sender, **kwargs):
    invalidate_catalog_caches()


@receiver([post_save, post_delete], sender=VideoElaboracion)
def clear_missing_videos_cache(sender, **kwargs):
    cache.delete(MISSING_VIDEOS_CACHE_KEY)


@receiver(connection_created)
def configure_sqlite_pragmas(sender, connection, **kwargs):
    if connection.vendor != "sqlite":
        return
    name = str(connection.settings_dict.get("NAME") or "")
    if name == ":memory:" or name.startswith("file:memorydb"):
        return
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=20000;")
        cursor.execute("PRAGMA foreign_keys=ON;")
