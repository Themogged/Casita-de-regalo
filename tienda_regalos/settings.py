import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .env import env_bool, env_int, env_list, load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_HOSTING_ENV_VARS = (
    "RENDER",
    "RENDER_EXTERNAL_HOSTNAME",
    "PYTHONANYWHERE_DOMAIN",
    "PYTHONANYWHERE_SITE",
)
_IS_HOSTED = any(os.getenv(name) for name in _HOSTING_ENV_VARS)
_IS_DEPLOY_CHECK = "--deploy" in sys.argv
_DEV_COMMANDS = {
    "runserver",
    "test",
    "makemigrations",
    "migrate",
    "shell",
    "check",
    "createsuperuser",
    "collectstatic",
    "cleanup_empty_carts",
    "cleanup_orphan_personalizations",
    "purge_expired_memories",
    "clearsessions",
    "audit_unused_media",
    "optimize_media_images",
}
_CLI_SCRIPT = Path(sys.argv[0]).name.lower() if sys.argv else ""
_CLI_SUBCMD = sys.argv[1].lower() if len(sys.argv) > 1 else ""
_IS_LOCAL_CLI = (
    not _IS_HOSTED
    and not _IS_DEPLOY_CHECK
    and "manage.py" in _CLI_SCRIPT
    and _CLI_SUBCMD in _DEV_COMMANDS
)

TESTING = _CLI_SUBCMD == "test"
_DEBUG_ENV = os.getenv("DJANGO_DEBUG")
if _DEBUG_ENV is not None:
    DEBUG = env_bool("DJANGO_DEBUG", False)
else:
    DEBUG = _IS_LOCAL_CLI

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if DEBUG or TESTING:
        SECRET_KEY = "dev-only-local-secret-change-in-production-0123456789abcdef"
    else:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY debe configurarse con una clave segura cuando DJANGO_DEBUG=False."
        )

_DEV_HOSTS = ["127.0.0.1", "localhost", "[::1]", "testserver"] if (DEBUG or TESTING) else []
ALLOWED_HOSTS = list(
    dict.fromkeys(
        env_list(
            "DJANGO_ALLOWED_HOSTS",
            "casita-de-regalos.onrender.com",
        )
        + _DEV_HOSTS
    )
)

_DEV_ORIGINS = ["http://127.0.0.1:8000", "http://localhost:8000"] if DEBUG else []
CSRF_TRUSTED_ORIGINS = list(
    dict.fromkeys(
        env_list(
            "DJANGO_CSRF_TRUSTED_ORIGINS",
            "https://casita-de-regalos.onrender.com",
        )
        + _DEV_ORIGINS
    )
)


INSTALLED_APPS = [
    "tienda_regalos.admin_apps.CasitaAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "productos",
    "carrito",
    "categorias",
    "pedidos",
    "cuentas",
    "asistente",
]


MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "tienda_regalos.middleware.RequestIDMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "tienda_regalos.middleware.AdminRateLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "tienda_regalos.middleware.SecurityHeadersMiddleware",
]


ROOT_URLCONF = "tienda_regalos.urls"


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "Templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csrf",
                "django.template.context_processors.media",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "carrito.context_processors.carrito_total",
                "productos.context_processors.categorias_menu",
                "productos.context_processors.business_links",
                "productos.context_processors.seo_context",
                "asistente.context_processors.assistant_account_context",
            ],
        },
    },
]


WSGI_APPLICATION = "tienda_regalos.wsgi.application"


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {
            "timeout": 20,
        },
    }
}


AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True


# STATIC FILES (CSS, JS, etc)
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}
WHITENOISE_MANIFEST_STRICT = False


# MEDIA (IMÁGENES SUBIDAS)
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"


DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


REDIS_URL = os.getenv("REDIS_URL", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "tienda_regalos",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "tienda-regalos-security",
        }
    }


SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = env_int("DJANGO_SESSION_COOKIE_AGE", 60 * 60 * 24 * 30, minimum=300)
SESSION_EXPIRE_AT_BROWSER_CLOSE = env_bool("DJANGO_SESSION_EXPIRE_AT_BROWSER_CLOSE", False)

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "account_profile"
LOGOUT_REDIRECT_URL = "inicio"

CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "tienda_regalos.seo_views.csrf_failure"

ADMIN_URL = os.getenv("DJANGO_ADMIN_URL", "admin/").strip("/") + "/"

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


ADMIN_LOGIN_MAX_ATTEMPTS = env_int("DJANGO_ADMIN_LOGIN_MAX_ATTEMPTS", 5, minimum=1)
ADMIN_LOGIN_BLOCK_MINUTES = env_int("DJANGO_ADMIN_LOGIN_BLOCK_MINUTES", 15, minimum=1)
CUSTOMER_LOGIN_MAX_ATTEMPTS = env_int("DJANGO_CUSTOMER_LOGIN_MAX_ATTEMPTS", 8, minimum=1)
CUSTOMER_LOGIN_BLOCK_MINUTES = env_int("DJANGO_CUSTOMER_LOGIN_BLOCK_MINUTES", 15, minimum=1)
CUSTOMER_SIGNUP_MAX_ATTEMPTS = env_int("DJANGO_CUSTOMER_SIGNUP_MAX_ATTEMPTS", 5, minimum=1)
CUSTOMER_SIGNUP_BLOCK_MINUTES = env_int("DJANGO_CUSTOMER_SIGNUP_BLOCK_MINUTES", 60, minimum=1)
CHECKOUT_REQUESTS_PER_MINUTE = env_int("DJANGO_CHECKOUT_REQUESTS_PER_MINUTE", 10, minimum=1)
TRUST_X_FORWARDED_FOR = env_bool("DJANGO_TRUST_X_FORWARDED_FOR", False)
TELEMETRY_EVENTS_PER_MINUTE = env_int("DJANGO_TELEMETRY_EVENTS_PER_MINUTE", 90, minimum=1)
BUSINESS_WHATSAPP_NUMBER = os.getenv("BUSINESS_WHATSAPP_NUMBER", "573116262155")
RESERVE_STOCK_ON_QUOTE = env_bool("DJANGO_RESERVE_STOCK_ON_QUOTE", True)

ASSISTANT_CB_FAILURE_THRESHOLD = env_int("DJANGO_ASSISTANT_CB_FAILURE_THRESHOLD", 3, minimum=1)
ASSISTANT_CB_OPEN_SECONDS = env_int("DJANGO_ASSISTANT_CB_OPEN_SECONDS", 60, minimum=5)
MAX_EXPORT_ROWS = env_int("DJANGO_MAX_EXPORT_ROWS", 5000, minimum=10)

_LOG_FORMATTER = "json" if (not DEBUG and not TESTING) else "simple"
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {
            "()": "tienda_regalos.logging.RequestIDFilter",
        },
    },
    "formatters": {
        "simple": {
            "format": "{asctime} {levelname} [{request_id}] {name} {message}",
            "style": "{",
        },
        "json": {
            "()": "tienda_regalos.logging.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": _LOG_FORMATTER,
            "filters": ["request_id"],
        },
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_REQUEST_LOG_LEVEL", "ERROR"),
            "propagate": False,
        },
        "django.security": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_SECURITY_LOG_LEVEL", "WARNING"),
            "propagate": False,
        },
        "storefront.requests": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_REQUEST_LOG_LEVEL", "WARNING"),
            "propagate": False,
        },
        "storefront.events": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_TELEMETRY_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "storefront.security": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_SECURITY_LOG_LEVEL", "WARNING"),
            "propagate": False,
        },
        "storefront.assistant": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_ASSISTANT_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
    },
}

SENTRY_DSN = os.getenv("SENTRY_DSN", "").strip()
if SENTRY_DSN and not TESTING:
    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=SENTRY_DSN,
            send_default_pii=False,
            traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.05")),
        )
    except ImportError:
        pass


# PRODUCCIÓN
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", not DEBUG)
SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", 31536000 if not DEBUG else 0, minimum=0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", not DEBUG)
SECURE_HSTS_PRELOAD = env_bool("DJANGO_SECURE_HSTS_PRELOAD", not DEBUG)
