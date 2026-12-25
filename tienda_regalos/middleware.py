import logging

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.dispatch import receiver
from django.http import HttpResponse

from .security import atomic_rate_hit


security_logger = logging.getLogger("storefront.security")


def client_ip(request):
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if settings.TRUST_X_FORWARDED_FOR and forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _admin_cache_key(ip_address):
    return f"admin-login-attempts:{ip_address}"


def _customer_cache_key(ip_address):
    return f"customer-login-attempts:{ip_address}"


def _signup_cache_key(ip_address):
    return f"customer-signup-attempts:{ip_address}"


def _is_customer_auth_path(path):
    return path.startswith(("/cuenta/ingresar/", "/cuenta/cambiar-clave/"))


def _is_customer_signup_path(path):
    return path.startswith("/cuenta/registro/")


@receiver(user_login_failed, dispatch_uid="tienda_regalos_failed_login")
def register_failed_login(sender, credentials, request, **kwargs):
    if request is None:
        return
    ip = client_ip(request)
    if request.path.startswith("/admin/login/"):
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
    if request.path.startswith("/admin/login/"):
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
            if request.path.startswith("/admin/login/"):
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
                    security_logger.warning("Signup rate limit reached ip=%s", ip)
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
        is_admin = request.path.startswith("/admin/")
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

        if request.path.startswith(("/admin/", "/cuenta/", "/carrito/")):
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"
            response["Expires"] = "0"
        return response
