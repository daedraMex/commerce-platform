"""Django settings for the commerce-platform backend.

Values come from environment variables, read from backend/.env when it exists.
See backend/.env.example for the full list.
"""

from datetime import timedelta
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured
from django.http.request import split_domain_port, validate_host

from apps.shared.domain.whatsapp import is_valid_whatsapp_number, normalize_whatsapp_number
from config.observability import init_sentry
from config.schedules import daily_mexico_city_backup

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, []),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

# The host that serves only label links. Empty means no host restriction, so local
# development and tests keep the label routes beside the admin and the API.
LABEL_HOST = env("LABEL_HOST", default="").strip()
if LABEL_HOST:
    _label_domain, _ = split_domain_port(LABEL_HOST)
    _allowed_domains = []
    for _allowed in ALLOWED_HOSTS:
        _allowed = _allowed.strip().lower()
        if _allowed in {"", "*"} or _allowed.startswith("."):
            _allowed_domains.append(_allowed)
        else:
            _domain, _ = split_domain_port(_allowed)
            _allowed_domains.append(_domain or _allowed)
    if not _label_domain or not validate_host(_label_domain, _allowed_domains):
        raise ImproperlyConfigured("LABEL_HOST must be covered by ALLOWED_HOSTS.")

# Reported by the liveness endpoint so a deploy can be verified.
APP_VERSION = env("APP_VERSION", default="dev")

# Error tracking (ADR-0037). Empty DSN disables Sentry, as in local development.
SENTRY_DSN = env("SENTRY_DSN", default="")
SENTRY_ENVIRONMENT = env("SENTRY_ENVIRONMENT", default="")

# Better Stack dead-man's-switch heartbeats: the stale-photo sweep after each run, the
# daily backup after every upload succeeds, and the VPS resource check after each
# successful run. Empty skips the ping.
BETTER_STACK_STALE_PHOTO_HEARTBEAT_URL = env("BETTER_STACK_STALE_PHOTO_HEARTBEAT_URL", default="")
BETTER_STACK_BACKUP_HEARTBEAT_URL = env("BETTER_STACK_BACKUP_HEARTBEAT_URL", default="")
BETTER_STACK_RESOURCES_HEARTBEAT_URL = env("BETTER_STACK_RESOURCES_HEARTBEAT_URL", default="")

# VPS health command (apps.health.management.commands.check_system_resources).
# It alerts Telegram only above these percentages and stays quiet at or below them.
# While a resource stays above, it reminds once per interval (hours).
ALERT_DISK_THRESHOLD_PERCENT = env.float("ALERT_DISK_THRESHOLD_PERCENT", default=80.0)
ALERT_MEMORY_THRESHOLD_PERCENT = env.float("ALERT_MEMORY_THRESHOLD_PERCENT", default=90.0)
ALERT_REMINDER_INTERVAL_HOURS = env.float("ALERT_REMINDER_INTERVAL_HOURS", default=6.0)
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID", default="")

# HTTPS behind Traefik. Secure by default whenever DEBUG is off, so a forgotten
# environment variable never deploys the API over plain HTTP; each value can still be
# overridden per environment in Dokploy. Traefik terminates TLS and sets
# X-Forwarded-Proto, which is what keeps the HTTPS redirect from looping.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=not DEBUG)
# Container healthchecks reach the API over plain HTTP inside the Docker network.
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/"]
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=not DEBUG)
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0 if DEBUG else 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=not DEBUG)
# Origins allowed to send unsafe requests with a CSRF cookie (the Django admin and
# Quetzal), for example https://api.berlekgroup.com,https://consola.berlekgroup.com.
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
# HSTS preload is not requested: the browser preload list covers the whole registrable
# domain (berlekgroup.com and every subdomain, mail included) and takes months to leave.
SILENCED_SYSTEM_CHECKS = ["security.W021"]

# Shared WhatsApp number for label links; a store may override it with Store.whatsapp_number.
# Digits only, with the country code, as wa.me expects them.
# A malformed value stops the boot rather than sending every scan to a broken wa.me link.
_label_whatsapp_number = env("LABEL_WHATSAPP_NUMBER", default="")
LABEL_WHATSAPP_NUMBER = normalize_whatsapp_number(_label_whatsapp_number)
if _label_whatsapp_number.strip() and not is_valid_whatsapp_number(LABEL_WHATSAPP_NUMBER):
    raise ImproperlyConfigured(
        "LABEL_WHATSAPP_NUMBER must be a WhatsApp number with country code and 8 to 15 digits."
    )

INSTALLED_APPS = [
    "config.apps.PlatformConfig",
    "config.admin.PlatformAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Registers the unaccent lookup used by the public catalog search.
    "django.contrib.postgres",
    "rest_framework",
    "drf_spectacular",
    # Records issued refresh tokens and blacklists used ones (ADR-0027).
    "rest_framework_simplejwt.token_blacklist",
    "apps.accounts",
    "apps.catalog",
    "apps.health",
    "apps.photos",
    "apps.printing",
    "apps.shared",
    "apps.stores",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "config.middleware.LabelHostMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.shared.interfaces.middleware.StoreHeaderMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {"default": env.db("DATABASE_URL")}

REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CELERY_BROKER_URL = REDIS_URL
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TASK_EAGER_PROPAGATES = CELERY_TASK_ALWAYS_EAGER
CELERY_TASK_IGNORE_RESULT = True
# Keep Django's JSON logging instead of letting Celery install a text handler on the root logger.
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
CELERY_BEAT_SCHEDULE = {
    "sweep-stale-photo-processing": {
        "task": "apps.photos.tasks.sweep_stale_photo_processing",
        "schedule": timedelta(minutes=5),
    },
    "prune-print-job-payloads": {
        "task": "apps.printing.tasks.prune_print_job_payloads",
        "schedule": timedelta(days=1),
    },
    # Platform task: 03:00 America/Mexico_City, independent of CELERY_TIMEZONE/USE_TZ.
    "daily-database-backup": {
        "task": "apps.shared.tasks.backup_database",
        "schedule": daily_mexico_city_backup(),
    },
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Derived WebP renditions of public product media, named by the URL field they feed.
# Bump MEDIA_RENDITION_VERSION when the encoding changes, so the immutable cache
# never serves bytes from an older algorithm under the same key.
MEDIA_RENDITION_SIZES = {"thumbnail": 320, "medium": 800}
MEDIA_RENDITION_VERSION = 1

# Public product media. R2 in staging and production; local files in development and tests.
R2_BUCKET_NAME = env("R2_BUCKET_NAME", default="")
R2_PRIVATE_BUCKET_NAME = env("R2_PRIVATE_BUCKET_NAME", default="")
R2_BACKUP_BUCKET_NAME = env("R2_BACKUP_BUCKET_NAME", default="")
R2_ACCESS_KEY_ID = env("R2_ACCESS_KEY_ID", default="")
R2_SECRET_ACCESS_KEY = env("R2_SECRET_ACCESS_KEY", default="")
# Backups use their own bucket-scoped token (ticket #248), separate from media.
R2_BACKUP_ACCESS_KEY_ID = env("R2_BACKUP_ACCESS_KEY_ID", default="")
R2_BACKUP_SECRET_ACCESS_KEY = env("R2_BACKUP_SECRET_ACCESS_KEY", default="")
R2_ENDPOINT_URL = env("R2_ENDPOINT_URL", default="")
R2_REGION_NAME = env("R2_REGION_NAME", default="auto")

# Encrypted PostgreSQL backups (manage.py backup_database, docs/deployment.md).
# Production writes daily and monthly dumps; staging keeps seven daily dumps only.
# There is no default environment: a missing value must fail, never write production.
BACKUP_ENVIRONMENT = env("BACKUP_ENVIRONMENT", default="")
BACKUP_AGE_RECIPIENT = env("BACKUP_AGE_RECIPIENT", default="")

# Private originals and previews. Never under MEDIA_ROOT and never in a public URL.
PRIVATE_MEDIA_ROOT = BASE_DIR / "private-media"
PHOTO_PREVIEW_LONG_SIDE = env.int("PHOTO_PREVIEW_LONG_SIDE", default=1600)
PHOTO_PROCESSING_STALE_AFTER = timedelta(
    minutes=env.int("PHOTO_PROCESSING_STALE_AFTER_MINUTES", default=15)
)

if R2_BUCKET_NAME and not R2_PRIVATE_BUCKET_NAME:
    raise ImproperlyConfigured("R2_PRIVATE_BUCKET_NAME is required when R2_BUCKET_NAME is set.")
if R2_BUCKET_NAME and R2_PRIVATE_BUCKET_NAME == R2_BUCKET_NAME:
    raise ImproperlyConfigured("The public and private buckets must have different names.")

S3_STORAGE_OPTIONS = {
    "access_key": R2_ACCESS_KEY_ID,
    "secret_key": R2_SECRET_ACCESS_KEY,
    "endpoint_url": R2_ENDPOINT_URL,
    "region_name": R2_REGION_NAME,
    "signature_version": "s3v4",
    "default_acl": None,
    "querystring_auth": False,
}

if R2_PRIVATE_BUCKET_NAME:
    private_storage = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            **S3_STORAGE_OPTIONS,
            "bucket_name": R2_PRIVATE_BUCKET_NAME,
            "object_parameters": {},
        },
    }
else:
    private_storage = {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": PRIVATE_MEDIA_ROOT},
    }

if R2_BUCKET_NAME:
    MEDIA_BASE_URL = env("MEDIA_BASE_URL", default="")
    if not MEDIA_BASE_URL:
        raise ImproperlyConfigured("MEDIA_BASE_URL is required when R2_BUCKET_NAME is set.")
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                **S3_STORAGE_OPTIONS,
                "bucket_name": R2_BUCKET_NAME,
                "object_parameters": {
                    "CacheControl": "public, max-age=31536000, immutable",
                },
            },
        },
        "private": private_storage,
        "staticfiles": {
            "BACKEND": "config.whitenoise_storage.CompressedManifestStaticFilesStorage",
        },
    }
else:
    MEDIA_BASE_URL = env("MEDIA_BASE_URL", default=f"http://localhost:8000{MEDIA_URL}")
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "private": private_storage,
        "staticfiles": {
            "BACKEND": "config.whitenoise_storage.CompressedManifestStaticFilesStorage",
        },
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Our own modules log at INFO so records such as create_store's survive without an acting user.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "config.logging.JSONFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "stream": "ext://sys.stdout",
        }
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "apps": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_VERSIONING_CLASS": "rest_framework.versioning.URLPathVersioning",
    "DEFAULT_VERSION": "v1",
    "ALLOWED_VERSIONS": ["v1"],
    "DEFAULT_PAGINATION_CLASS": "config.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
    ],
    "EXCEPTION_HANDLER": "config.exceptions.problem_details_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Commerce Platform API",
    "DESCRIPTION": "Multi-store commerce platform API.",
    "VERSION": "1.0.0",
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "SERVE_AUTHENTICATION": [],
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "CheckStatus": [("ok", "ok"), ("error", "error")],
    },
}

# Explicit values, because reading the lazy settings object while settings is being
# imported would recurse into this module.
init_sentry(dsn=SENTRY_DSN, release=APP_VERSION, environment=SENTRY_ENVIRONMENT)
