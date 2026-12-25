import os

from django.core.exceptions import ImproperlyConfigured

from .env import env_bool, env_int, env_list
from .settings import *  # noqa: F401,F403

PYTHONANYWHERE_HOST = os.getenv(
    "PYTHONANYWHERE_HOST",
    "casitaderegalos.pythonanywhere.com",
).strip()

DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY or SECRET_KEY.startswith("dev-only-"):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY debe configurarse con una clave segura en producción."
    )

_PA_DEV_HOSTS = ["127.0.0.1", "localhost", "[::1]", "testserver"] if DEBUG else []
ALLOWED_HOSTS = list(
    dict.fromkeys(env_list("DJANGO_ALLOWED_HOSTS", PYTHONANYWHERE_HOST) + _PA_DEV_HOSTS)
)

_PA_DEV_ORIGINS = ["http://127.0.0.1:8000", "http://localhost:8000"] if DEBUG else []
CSRF_TRUSTED_ORIGINS = list(
    dict.fromkeys(
        env_list("DJANGO_CSRF_TRUSTED_ORIGINS", f"https://{PYTHONANYWHERE_HOST}") + _PA_DEV_ORIGINS
    )
)

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", 31536000, minimum=0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", True)
SECURE_HSTS_PRELOAD = env_bool("DJANGO_SECURE_HSTS_PRELOAD", True)

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
WHITENOISE_MANIFEST_STRICT = False
