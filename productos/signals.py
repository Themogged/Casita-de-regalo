from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .context_processors import ASSISTANT_CATALOG_CACHE_KEY, CATEGORIES_MENU_CACHE_KEY
from .models import Categoria, Producto


def invalidate_catalog_caches():
    cache.delete(CATEGORIES_MENU_CACHE_KEY)
    cache.delete(ASSISTANT_CATALOG_CACHE_KEY)


@receiver([post_save, post_delete], sender=Categoria)
@receiver([post_save, post_delete], sender=Producto)
def clear_categories_menu_cache(sender, **kwargs):
    invalidate_catalog_caches()
