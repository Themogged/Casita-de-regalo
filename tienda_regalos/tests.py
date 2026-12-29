import json
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.core.management import call_command
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from tienda_regalos.middleware import AdminRateLimitMiddleware, SecurityHeadersMiddleware


class BrandAssetTests(SimpleTestCase):
    def test_favicons_optimizados_estan_disponibles(self):
        assets = (
            "productos/img/brand-casita-favicon-16.png",
            "productos/img/brand-casita-favicon-32.png",
            "productos/img/brand-casita-favicon-48.png",
            "productos/img/brand-casita-favicon.ico",
            "productos/img/brand-casita-apple-touch-icon.png",
            "productos/img/brand-casita-icon-192.png",
            "productos/img/brand-casita-icon-512.png",
            "productos/site.webmanifest",
        )

        for asset in assets:
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))

    def test_rutas_convencionales_apuntan_a_los_nuevos_iconos(self):
        redirects = {
            "/favicon.ico": (
                f"{settings.STATIC_URL.rstrip('/')}/productos/img/brand-casita-favicon.ico"
            ),
            "/apple-touch-icon.png": (
                f"{settings.STATIC_URL.rstrip('/')}/productos/img/brand-casita-apple-touch-icon.png"
            ),
        }

        for path, expected_url in redirects.items():
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertRedirects(
                    response,
                    expected_url,
                    status_code=301,
                    fetch_redirect_response=False,
                )

    def test_manifest_declara_iconos_de_alta_resolucion(self):
        manifest_path = finders.find("productos/site.webmanifest")

        with open(manifest_path, encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)

        self.assertEqual(manifest["name"], "Casita de Regalos")
        self.assertEqual(
            {icon["sizes"] for icon in manifest["icons"]},
            {"192x192", "512x512"},
        )


class EnsureSuperuserCommandTests(TestCase):
    def setUp(self):
        self.original_env = {
            "DJANGO_SUPERUSER_USERNAME": os.environ.get("DJANGO_SUPERUSER_USERNAME"),
            "DJANGO_SUPERUSER_EMAIL": os.environ.get("DJANGO_SUPERUSER_EMAIL"),
            "DJANGO_SUPERUSER_PASSWORD": os.environ.get("DJANGO_SUPERUSER_PASSWORD"),
            "DJANGO_SUPERUSER_RESET_PASSWORD": os.environ.get("DJANGO_SUPERUSER_RESET_PASSWORD"),
        }

    def tearDown(self):
        for key, value in self.original_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_ensure_superuser_crea_usuario_cuando_hay_variables(self):
        os.environ["DJANGO_SUPERUSER_USERNAME"] = "adminrender"
        os.environ["DJANGO_SUPERUSER_EMAIL"] = "adminrender@example.com"
        os.environ["DJANGO_SUPERUSER_PASSWORD"] = "ClaveSegura123!"

        call_command("ensure_superuser")

        user_model = get_user_model()
        user = user_model.objects.get(username="adminrender")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertEqual(user.email, "adminrender@example.com")

    def test_ensure_superuser_no_crea_usuario_si_faltan_variables(self):
        os.environ.pop("DJANGO_SUPERUSER_USERNAME", None)
        os.environ.pop("DJANGO_SUPERUSER_EMAIL", None)
        os.environ.pop("DJANGO_SUPERUSER_PASSWORD", None)

        call_command("ensure_superuser")

        user_model = get_user_model()
        self.assertEqual(user_model.objects.count(), 0)


class SecurityHeadersMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def _get_response(self, path="/"):
        middleware = SecurityHeadersMiddleware(lambda request: HttpResponse("ok"))
        return middleware(self.factory.get(path))

    def test_agrega_headers_defensivos(self):
        response = self._get_response("/")

        self.assertIn("Content-Security-Policy", response)
        self.assertIn("https://fonts.googleapis.com", response["Content-Security-Policy"])
        self.assertIn("https://fonts.gstatic.com", response["Content-Security-Policy"])
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["Origin-Agent-Cluster"], "?1")

    def test_admin_no_debe_quedar_cacheado(self):
        response = self._get_response("/admin/")

        self.assertEqual(response["Cache-Control"], "no-store, no-cache, must-revalidate, max-age=0")
        self.assertEqual(response["Pragma"], "no-cache")
        self.assertEqual(response["Expires"], "0")

    def test_cuenta_y_carrito_no_deben_quedar_cacheados(self):
        for path in ("/cuenta/", "/cuenta/memoria/", "/carrito/"):
            with self.subTest(path=path):
                response = self._get_response(path)
                self.assertEqual(
                    response["Cache-Control"],
                    "no-store, no-cache, must-revalidate, max-age=0",
                )


class LoginRateLimitMiddlewareTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.factory = RequestFactory()

    @override_settings(
        CUSTOMER_LOGIN_MAX_ATTEMPTS=1,
        CUSTOMER_LOGIN_BLOCK_MINUTES=5,
    )
    def test_bloquea_temporalmente_login_de_cliente_sin_exponer_credenciales(self):
        cache.set("customer-login-attempts:127.0.0.1", 1, timeout=300)
        request = self.factory.post(
            "/cuenta/ingresar/",
            {"username": "cliente", "password": "secreto"},
            REMOTE_ADDR="127.0.0.1",
        )
        middleware = AdminRateLimitMiddleware(lambda request: HttpResponse("ok"))

        response = middleware(request)

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "300")
        self.assertNotContains(response, "cliente", status_code=429)
        self.assertNotContains(response, "secreto", status_code=429)

    @override_settings(
        CUSTOMER_LOGIN_MAX_ATTEMPTS=1,
        CUSTOMER_LOGIN_BLOCK_MINUTES=5,
    )
    def test_bloquea_intentos_repetidos_de_cambio_de_contrasena(self):
        cache.set("customer-login-attempts:127.0.0.1", 1, timeout=300)
        request = self.factory.post(
            "/cuenta/cambiar-clave/",
            {"username": "cliente", "current_password": "secreto"},
            REMOTE_ADDR="127.0.0.1",
        )
        middleware = AdminRateLimitMiddleware(lambda request: HttpResponse("ok"))

        response = middleware(request)

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "300")
        self.assertNotContains(response, "cliente", status_code=429)
        self.assertNotContains(response, "secreto", status_code=429)


class ResponseCompressionTests(TestCase):
    def test_comprime_html_publico_para_clientes_compatibles(self):
        response = self.client.get("/", HTTP_ACCEPT_ENCODING="gzip")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Encoding"], "gzip")
        self.assertIn("Accept-Encoding", response["Vary"])


class TelemetryTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_acepta_evento_y_descarta_contexto_no_autorizado(self):
        with self.assertLogs("storefront.events", level="INFO") as captured:
            response = self.client.post(
                reverse("collect_event"),
                data=json.dumps(
                    {
                        "event": "cart_add",
                        "path": "/catalogo/?correo=privado@example.com",
                        "product_id": 12,
                        "context": {
                            "status": "added",
                            "email": "privado@example.com",
                        },
                    }
                ),
                content_type="application/json",
                secure=True,
            )

        self.assertEqual(response.status_code, 202)
        self.assertIn('\"path\":\"/catalogo/\"', captured.output[0])
        self.assertNotIn("privado@example.com", captured.output[0])

    def test_rechaza_evento_desconocido(self):
        response = self.client.post(
            reverse("collect_event"),
            data=json.dumps({"event": "capturar_datos"}),
            content_type="application/json",
            secure=True,
        )
        self.assertEqual(response.status_code, 400)

    @override_settings(TELEMETRY_EVENTS_PER_MINUTE=1)
    def test_limita_rafagas_de_eventos(self):
        payload = json.dumps({"event": "page_view"})
        first = self.client.post(reverse("collect_event"), payload, content_type="application/json")
        second = self.client.post(reverse("collect_event"), payload, content_type="application/json")

        self.assertEqual(first.status_code, 202)
        self.assertEqual(second.status_code, 429)

    def test_rechaza_content_length_no_numerico(self):
        response = self.client.post(
            reverse("collect_event"),
            data=json.dumps({"event": "page_view"}),
            content_type="application/json",
            CONTENT_LENGTH="abc",
        )
        self.assertEqual(response.status_code, 400)


class SecurityRegressionTests(TestCase):
    def test_robots_bloquea_rutas_privadas(self):
        response = self.client.get(reverse("robots_txt"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Disallow: /cuenta/")
        self.assertContains(response, "Disallow: /eventos/")

    def test_safe_spreadsheet_text_neutraliza_formulas_y_control_chars(self):
        from tienda_regalos.security import safe_spreadsheet_text

        self.assertEqual(safe_spreadsheet_text("=CMD('calc')"), "'=CMD('calc')")
        self.assertEqual(safe_spreadsheet_text("+1+1"), "'+1+1")
        self.assertEqual(safe_spreadsheet_text("hola\x07mundo"), "holamundo")

    def test_assistant_rate_limit_sin_cookies_usa_ip(self):
        from django.core.cache import cache

        cache.clear()
        with override_settings(CACHES=settings.CACHES):
            for _ in range(40):
                self.client.cookies.clear()
                resp = self.client.post(
                    reverse("assistant_chat"),
                    data=json.dumps({"message": "hola"}),
                    content_type="application/json",
                    REMOTE_ADDR="198.51.100.7",
                )
                self.assertEqual(resp.status_code, 200)
            self.client.cookies.clear()
            blocked = self.client.post(
                reverse("assistant_chat"),
                data=json.dumps({"message": "hola"}),
                content_type="application/json",
                REMOTE_ADDR="198.51.100.7",
            )
            self.assertEqual(blocked.status_code, 429)

    def test_assistant_no_confunde_edad_con_presupuesto(self):
        from productos.assistant_service import _detect_price_range

        result = _detect_price_range("cumple 15 anos, tengo 50 mil")
        self.assertIsNotNone(result)
        self.assertEqual(result[1], 50000)
        self.assertGreaterEqual(result[0], 20000)

    def test_assistant_no_guarda_dato_pendiente_en_turno_no_relacionado(self):
        from django.contrib.auth import get_user_model
        from asistente.memory import get_memory_profile
        from asistente.models import AssistantMemory

        user = get_user_model().objects.create_user("cliente-consent", password="ClaveSegura2026!")
        profile = get_memory_profile(user)
        profile.memory_enabled = True
        profile.save(update_fields=["memory_enabled"])
        self.client.force_login(user)

        first = self.client.post(
            reverse("assistant_chat"),
            data=json.dumps({"message": "mi talla es M"}),
            content_type="application/json",
            secure=True,
        )
        self.assertEqual(first.json()["memory_event"], "consent_required")

        second = self.client.post(
            reverse("assistant_chat"),
            data=json.dumps({"message": "busco un estilo actualizado"}),
            content_type="application/json",
            secure=True,
        )
        self.assertNotEqual(second.json()["memory_event"], "saved")
        self.assertFalse(AssistantMemory.objects.filter(user=user, key="usual_size").exists())

    def test_format_cop_y_whatsapp_normalizan_valores(self):
        from tienda_regalos.formatting import format_cop, format_phone_display
        from productos.whatsapp import build_whatsapp_url

        self.assertEqual(format_cop("81000.60"), "$81.001")
        self.assertEqual(format_cop("81000", with_suffix=True), "$81.000 COP")
        self.assertEqual(format_phone_display("+57 311-626-2155"), "+57 311 626 2155")
        self.assertTrue(build_whatsapp_url("hola", number="+57 311-626-2155").startswith("https://wa.me/573116262155?"))

    def test_csp_storefront_sin_unsafe_inline_en_script_src(self):
        for route in (reverse("inicio"), reverse("disena_regalo")):
            with self.subTest(route=route):
                response = self.client.get(route)
                csp = response["Content-Security-Policy"]
                script_src = next(p.strip() for p in csp.split(";") if p.strip().startswith("script-src"))
                self.assertEqual(script_src, "script-src 'self'")

        admin_response = self.client.get("/admin/login/")
        admin_csp = admin_response["Content-Security-Policy"]
        admin_script_src = next(p.strip() for p in admin_csp.split(";") if p.strip().startswith("script-src"))
        self.assertIn("'unsafe-inline'", admin_script_src)


class IndustrialGradeTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_signup_rate_limit_aplica_en_ruta_real_crear(self):
        signup_url = reverse("account_signup")
        self.assertEqual(signup_url, "/cuenta/crear/")
        with override_settings(CUSTOMER_SIGNUP_MAX_ATTEMPTS=2, CUSTOMER_SIGNUP_BLOCK_MINUTES=5):
            r1 = self.client.post(signup_url, {}, REMOTE_ADDR="198.51.100.42")
            r2 = self.client.post(signup_url, {}, REMOTE_ADDR="198.51.100.42")
            r3 = self.client.post(signup_url, {}, REMOTE_ADDR="198.51.100.42")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r3.status_code, 429)

    def test_request_id_middleware_genera_y_propaga_header(self):
        response = self.client.get(reverse("healthz"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get("X-Request-ID"))

        custom_id = "req-trace-12345678"
        response2 = self.client.get(reverse("healthz"), HTTP_X_REQUEST_ID=custom_id)
        self.assertEqual(response2.get("X-Request-ID"), custom_id)

        # Malicious header should be replaced safely
        response3 = self.client.get(reverse("healthz"), HTTP_X_REQUEST_ID="bad\nheader!!")
        self.assertNotEqual(response3.get("X-Request-ID"), "bad\nheader!!")

    def test_healthz_y_readyz_responden_json(self):
        h = self.client.get(reverse("healthz"))
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json(), {"status": "ok"})

        r = self.client.get(reverse("readyz"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ready")
        self.assertTrue(r.json()["checks"]["database"])
        self.assertTrue(r.json()["checks"]["cache"])

    def test_handlers_de_error_y_csrf_failure_renderizan(self):
        from django.test import RequestFactory
        from tienda_regalos.seo_views import custom_400, custom_403, custom_500, csrf_failure

        rf = RequestFactory()
        req = rf.get("/")
        self.assertEqual(custom_400(req, Exception("bad")).status_code, 400)
        self.assertEqual(custom_403(req, Exception("denied")).status_code, 403)
        self.assertEqual(custom_500(req).status_code, 500)
        csrf_resp = csrf_failure(req, reason="token missing")
        self.assertEqual(csrf_resp.status_code, 403)
        self.assertContains(csrf_resp, "Tu formulario venci", status_code=403)

    def test_sitemap_cache_se_invalida_al_crear_producto(self):
        from productos.models import Producto

        first = self.client.get(reverse("sitemap_xml"))
        self.assertEqual(first.status_code, 200)
        p = Producto.objects.create(nombre="Producto Sitemap", precio=50000, stock=5)
        second = self.client.get(reverse("sitemap_xml"))
        self.assertContains(second, f"/producto/{p.id}/")

    def test_json_formatter_emite_json_valido_con_request_id(self):
        import logging
        from tienda_regalos.logging import JsonFormatter, set_current_request_id

        set_current_request_id("trace-abc-99999")
        try:
            record = logging.LogRecord("storefront.test", logging.WARNING, __file__, 1, "boom", (), None)
            payload = json.loads(JsonFormatter().format(record))
        finally:
            set_current_request_id("-")
        self.assertEqual(payload["level"], "WARNING")
        self.assertEqual(payload["request_id"], "trace-abc-99999")
        self.assertEqual(payload["message"], "boom")
        self.assertIn("ts", payload)
