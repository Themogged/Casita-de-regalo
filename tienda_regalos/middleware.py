import logging
import re
import time
import uuid

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.dispatch import receiver
from django.http import HttpResponse
from django.urls import NoReverseMatch, reverse

from .logging import set_current_request_id
from .security import atomic_rate_hit


security_logger = logging.getLogger("storefront.security")
request_logger = logging.getLogger("storefront.requests")
_REQUEST_ID_SAFE_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def client_ip(request):
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if settings.TRUST_X_FORWARDED_FOR and forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _admin_login_prefix():
    admin_url = getattr(settings, "ADMIN_URL", "admin/").strip("/")
    return f"/{admin_url}/login/" if admin_url else "/admin/login/"


def _admin_cache_key(ip_address):
    return f"admin-login-attempts:{ip_address}"


def _customer_cache_key(ip_address):
    return f"customer-login-attempts:{ip_address}"


def _signup_cache_key(ip_address):
    return f"customer-signup-attempts:{ip_address}"


def _is_admin_login_path(path):
    return path.startswith(_admin_login_prefix()) or path.startswith("/admin/login/")


def _is_customer_auth_path(path):
    return path.startswith(("/cuenta/ingresar/", "/cuenta/cambiar-clave/"))


def _is_customer_signup_path(path):
    try:
        signup_path = reverse("account_signup")
    except NoReverseMatch:
        signup_path = "/cuenta/crear/"
    return path.startswith((signup_path, "/cuenta/crear/", "/cuenta/registro/"))


class RequestIDMiddleware:
    """Assigns a correlation ID per request and exposes it via X-Request-ID and logs."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = str(request.META.get("HTTP_X_REQUEST_ID") or "").strip()
        request_id = incoming if _REQUEST_ID_SAFE_RE.match(incoming) else uuid.uuid4().hex
        request.request_id = request_id
        set_current_request_id(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
        finally:
            duration_ms = round((time.monotonic() - started) * 1000, 1)
            set_current_request_id("-")
        response.setdefault("X-Request-ID", request_id)
        if response.status_code >= 500:
            request_logger.error(
                "HTTP %s method=%s path=%s duration_ms=%s request_id=%s",
                response.status_code,
                request.method,
                request.path[:200],
                duration_ms,
                request_id,
            )
        return response


@receiver(user_login_failed, dispatch_uid="tienda_regalos_failed_login")
def register_failed_login(sender, credentials, request, **kwargs):
    if request is None:
        return
    ip = client_ip(request)
    if _is_admin_login_path(request.path):
        cache_key = _admin_cache_key(ip)
        timeout = settings.ADMIN_LOGIN_BLOCK_MINUTES * 60
    elif _is_customer_auth_path(request.path):
        cache_key = _customer_cache_key(ip)
        timeout = settings.CUSTOMER_LOGIN_BLOCK_MINUTES * 60
    else:
        return
    attempts = atomic_rate_hit(cache_key, timeout)
    security_logger.warning("Failed login attempt path=%s ip=%s count=%s", request.path, ip, attempts)


@receiver(user_logged_in, dispatch_uid="tienda_regalos_reset_login_attempts")
def reset_login_attempts(sender, request, user, **kwargs):
    if request is None:
        return
    ip = client_ip(request)
    if _is_admin_login_path(request.path):
        cache.delete(_admin_cache_key(ip))
    elif _is_customer_auth_path(request.path):
        cache.delete(_customer_cache_key(ip))


class AdminRateLimitMiddleware:
    """Limits staff/customer login attempts and customer signups without storing credentials."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST":
            ip = client_ip(request)
            if _is_admin_login_path(request.path):
                cache_key = _admin_cache_key(ip)
                limit = settings.ADMIN_LOGIN_MAX_ATTEMPTS
                retry_after = settings.ADMIN_LOGIN_BLOCK_MINUTES * 60
                if cache.get(cache_key, 0) >= limit:
                    return self._too_many_requests(retry_after)
            elif _is_customer_auth_path(request.path):
                cache_key = _customer_cache_key(ip)
                limit = settings.CUSTOMER_LOGIN_MAX_ATTEMPTS
                retry_after = settings.CUSTOMER_LOGIN_BLOCK_MINUTES * 60
                if cache.get(cache_key, 0) >= limit:
                    return self._too_many_requests(retry_after)
            elif _is_customer_signup_path(request.path):
                cache_key = _signup_cache_key(ip)
                limit = getattr(settings, "CUSTOMER_SIGNUP_MAX_ATTEMPTS", 5)
                retry_after = getattr(settings, "CUSTOMER_SIGNUP_BLOCK_MINUTES", 60) * 60
                if atomic_rate_hit(cache_key, retry_after) > limit:
                    security_logger.warning("Signup rate limit reached ip=%s path=%s", ip, request.path)
                    return self._too_many_requests(retry_after)

        return self.get_response(request)

    @staticmethod
    def _too_many_requests(retry_after):
        response = HttpResponse(
            "Demasiados intentos de acceso. Espera unos minutos e intenta de nuevo.",
            status=429,
        )
        response["Retry-After"] = str(retry_after)
        return response


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        admin_prefix = f"/{getattr(settings, 'ADMIN_URL', 'admin/').strip('/')}/"
        is_admin = request.path.startswith(("/admin/", admin_prefix))
        script_src = "script-src 'self' 'unsafe-inline'" if is_admin else "script-src 'self'"
        csp_parts = [
            "default-src 'self'",
            "base-uri 'self'",
            "object-src 'none'",
            "frame-ancestors 'none'",
            "img-src 'self' data: blob:",
            "media-src 'self'",
            "font-src 'self' data: https://fonts.gstatic.com",
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
            script_src,
            "connect-src 'self'",
            "form-action 'self'",
        ]
        response.setdefault("Content-Security-Policy", "; ".join(csp_parts))
        response.setdefault("Referrer-Policy", settings.SECURE_REFERRER_POLICY)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.setdefault("Cross-Origin-Resource-Policy", "same-site")
        response.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        response.setdefault("Origin-Agent-Cluster", "?1")

        if request.path.startswith((admin_prefix, "/admin/", "/cuenta/", "/carrito/")):
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"
            response["Expires"] = "0"
        return response
