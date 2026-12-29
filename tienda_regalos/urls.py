from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from .seo_views import healthz, readyz, robots_txt, sitemap_xml
from .telemetry_views import collect_event


handler400 = "tienda_regalos.seo_views.custom_400"
handler403 = "tienda_regalos.seo_views.custom_403"
handler404 = "tienda_regalos.seo_views.custom_404"
handler500 = "tienda_regalos.seo_views.custom_500"


admin.site.site_header = "Casita de Regalos"
admin.site.site_title = "Casita de Regalos"
admin.site.index_title = "Centro de gestión"

_admin_path = f"{getattr(settings, 'ADMIN_URL', 'admin/').strip('/')}/"

urlpatterns = [
    path(
        "favicon.ico",
        RedirectView.as_view(
            url=f"{settings.STATIC_URL.rstrip('/')}/productos/img/brand-casita-favicon.ico",
            permanent=True,
        ),
        name="favicon",
    ),
    path(
        "apple-touch-icon.png",
        RedirectView.as_view(
            url=f"{settings.STATIC_URL.rstrip('/')}/productos/img/brand-casita-apple-touch-icon.png",
            permanent=True,
        ),
        name="apple_touch_icon",
    ),
    path("healthz/", healthz, name="healthz"),
    path("readyz/", readyz, name="readyz"),
    path(_admin_path, admin.site.urls),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("sitemap.xml", sitemap_xml, name="sitemap_xml"),
    path("eventos/", collect_event, name="collect_event"),
    path("", include("productos.urls")),
    path("categoria/", include("categorias.urls")),
    path("carrito/", include("carrito.urls")),
    path("cuenta/memoria/", include("asistente.urls")),
    path("cuenta/", include("cuentas.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
