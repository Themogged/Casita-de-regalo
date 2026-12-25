from urllib.parse import urlencode

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.templatetags.static import static
from django.urls import reverse

from tienda_regalos.formatting import format_phone_display

from .models import Categoria
from .selectors import INFANTIL_CATEGORY_ALIASES
from .whatsapp import (
    CATEGORY_INFO_MESSAGE,
    COVERAGE_INFO_MESSAGE,
    DEFAULT_ASSISTANCE_MESSAGE,
    GENERAL_INFO_MESSAGE,
    PAYMENT_DATA_MESSAGE,
    PERSONALIZATION_MESSAGE,
    build_whatsapp_url,
)

CATEGORIES_MENU_CACHE_KEY = "productos:categorias-menu:v2"
ASSISTANT_CATALOG_CACHE_KEY = "assistant.catalog.context"
CATEGORIES_MENU_CACHE_SECONDS = 300
INSTAGRAM_URL = "https://www.instagram.com/casitaregalos/"


def categorias_menu(request):
    categorias = cache.get(CATEGORIES_MENU_CACHE_KEY)
    if categorias is None:
        categorias = list(
            Categoria.objects.annotate(
                total_productos=Count(
                    "producto",
                    filter=Q(producto__activo=True, producto__stock__gt=0),
                )
            )
            .filter(total_productos__gt=0)
            .order_by("nombre")
            .values("id", "nombre")
        )
        infantil_preferida = None
        for nombre_preferido in INFANTIL_CATEGORY_ALIASES:
            for categoria in categorias:
                if categoria["nombre"] == nombre_preferido:
                    infantil_preferida = categoria
                    break
            if infantil_preferida:
                break

        if infantil_preferida:
            categorias = [
                categoria
                for categoria in categorias
                if categoria["nombre"] not in INFANTIL_CATEGORY_ALIASES
            ]
            categorias.append(infantil_preferida)

        cache.set(CATEGORIES_MENU_CACHE_KEY, categorias, CATEGORIES_MENU_CACHE_SECONDS)

    return {"categorias_menu": categorias}


def business_links(request):
    if request.path.startswith("/admin/"):
        return {}
    return {
        "whatsapp_assistance_url": build_whatsapp_url(DEFAULT_ASSISTANCE_MESSAGE),
        "whatsapp_general_info_url": build_whatsapp_url(GENERAL_INFO_MESSAGE),
        "whatsapp_payment_url": build_whatsapp_url(PAYMENT_DATA_MESSAGE),
        "whatsapp_category_info_url": build_whatsapp_url(CATEGORY_INFO_MESSAGE),
        "whatsapp_personalization_url": build_whatsapp_url(PERSONALIZATION_MESSAGE),
        "whatsapp_coverage_url": build_whatsapp_url(COVERAGE_INFO_MESSAGE),
        "business_phone_display": format_phone_display(settings.BUSINESS_WHATSAPP_NUMBER),
        "instagram_url": INSTAGRAM_URL,
    }


def seo_context(request):
    canonical = request.build_absolute_uri(request.path)
    pagination = {}
    if request.path == reverse("catalogo"):
        for key in ("categoria", "page"):
            value = request.GET.get(key, "")
            if value.isdecimal() and len(value) <= 18 and int(value) > 0:
                pagination[key] = str(int(value))
    if pagination:
        canonical += "?" + urlencode(pagination)
    private = request.path.startswith(("/cuenta/", "/carrito/", "/admin/", "/pedidos/"))
    return {
        "canonical_page_url": canonical,
        "default_og_image_url": request.build_absolute_uri(
            static("productos/img/brand-casita-icon-512.png")
        ),
        "robots_policy": "noindex, follow" if private or request.GET.get("q") else "index, follow",
    }
