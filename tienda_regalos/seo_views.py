import logging

from django.core.cache import cache
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import escape

from productos.models import Producto


logger = logging.getLogger("storefront.requests")

SITEMAP_CACHE_KEY_PREFIX = "seo:sitemap-xml:v1"
SITEMAP_CACHE_SECONDS = 900

SITEMAP_STATIC_ROUTES = [
    ("inicio", "daily", "1.0"),
    ("catalogo", "daily", "0.95"),
    ("disena_regalo", "weekly", "0.9"),
    ("como_comprar", "monthly", "0.8"),
    ("preguntas_frecuentes", "monthly", "0.7"),
    ("terminos_condiciones", "yearly", "0.4"),
    ("aviso_privacidad", "yearly", "0.3"),
]


def _absolute_url(request, path):
    return request.build_absolute_uri(path)


def _sitemap_cache_key(request):
    host = request.get_host().lower().replace(":", "_")
    scheme = "https" if request.is_secure() else "http"
    return f"{SITEMAP_CACHE_KEY_PREFIX}:{scheme}:{host}"


def clear_sitemap_cache():
    # LocMemCache doesn't support delete_pattern; bump version key cleanly.
    version = cache.get("seo:sitemap-version", 1)
    cache.set("seo:sitemap-version", version + 1, None)


def healthz(request):
    return JsonResponse({"status": "ok"})


def readyz(request):
    checks = {"database": False, "cache": False}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        checks["database"] = True
    except Exception:
        logger.exception("Readiness DB check failed")

    try:
        probe_key = "healthz:cache-probe"
        cache.set(probe_key, "1", timeout=10)
        checks["cache"] = cache.get(probe_key) == "1"
    except Exception:
        logger.exception("Readiness cache check failed")

    healthy = all(checks.values())
    return JsonResponse(
        {"status": "ready" if healthy else "degraded", "checks": checks},
        status=200 if healthy else 503,
    )


def robots_txt(request):
    sitemap_url = _absolute_url(request, reverse("sitemap_xml"))
    content = "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Disallow: /admin/",
            "Disallow: /carrito/",
            "Disallow: /cuenta/",
            "Disallow: /eventos/",
            "Disallow: /healthz/",
            "Disallow: /readyz/",
            "",
            f"Sitemap: {sitemap_url}",
            "",
        ]
    )
    return HttpResponse(content, content_type="text/plain; charset=utf-8")


def sitemap_xml(request):
    version = cache.get("seo:sitemap-version", 1)
    cache_key = f"{_sitemap_cache_key(request)}:v{version}"
    cached_xml = cache.get(cache_key)
    if cached_xml is not None:
        return HttpResponse(cached_xml, content_type="application/xml; charset=utf-8")

    url_items = []
    for route_name, changefreq, priority in SITEMAP_STATIC_ROUTES:
        url_items.append(
            {
                "loc": _absolute_url(request, reverse(route_name)),
                "changefreq": changefreq,
                "priority": priority,
                "lastmod": "",
            }
        )

    productos = (
        Producto.objects.filter(activo=True, stock__gt=0)
        .order_by("id")
        .only("id", "fecha_creacion")
    )
    for producto in productos:
        url_items.append(
            {
                "loc": _absolute_url(request, reverse("detalle_producto", args=[producto.id])),
                "changefreq": "weekly",
                "priority": "0.8",
                "lastmod": producto.fecha_creacion.date().isoformat() if producto.fecha_creacion else "",
            }
        )

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for item in url_items:
        lines.append("  <url>")
        lines.append(f'    <loc>{escape(item["loc"])}</loc>')
        if item["lastmod"]:
            lines.append(f'    <lastmod>{item["lastmod"]}</lastmod>')
        lines.append(f'    <changefreq>{item["changefreq"]}</changefreq>')
        lines.append(f'    <priority>{item["priority"]}</priority>')
        lines.append("  </url>")
    lines.append("</urlset>")

    xml_payload = "\n".join(lines)
    cache.set(cache_key, xml_payload, timeout=SITEMAP_CACHE_SECONDS)
    return HttpResponse(xml_payload, content_type="application/xml; charset=utf-8")


def custom_400(request, exception):
    return render(request, "400.html", {"robots_policy": "noindex, follow"}, status=400)


def custom_403(request, exception):
    return render(request, "403.html", {"robots_policy": "noindex, follow"}, status=403)


def custom_404(request, exception):
    return render(request, "404.html", {"robots_policy": "noindex, follow"}, status=404)


def custom_500(request):
    return render(request, "500.html", status=500)


def csrf_failure(request, reason=""):
    logger.warning("CSRF verification failed path=%s reason=%s", request.path, reason)
    return render(
        request,
        "403_csrf.html",
        {"robots_policy": "noindex, nofollow"},
        status=403,
    )
