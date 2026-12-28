"""An ordinary Django project with synthetic data. Only for development."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
SECRET_KEY = "only-for-development"  # noqa: S105
DEBUG = True
# The last is this machine, as the Android emulator sees it.
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "10.0.2.2"]
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.messages",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "fieldroom",
    "jobs",
]
MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
ROOT_URLCONF = "project.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
if os.environ.get("FIELDROOM_DB") == "postgresql":
    # Where it is comes from PGHOST, PGUSER and the like, which PostgreSQL's own library reads.
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("PGDATABASE", "postgres"),
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "static/"
# No MEDIA_URL: the photos are only shown in the admin.
MEDIA_ROOT = BASE_DIR / "media"
TIME_ZONE = "UTC"
USE_TZ = True

# Whoever knows these names is let in, so they only work with DEBUG and are only for made-up data.
FIELDROOM_SITE = "fieldroom.development.DevelopmentSite"
FIELDROOM_DEVELOPMENT_TOKENS = {"development-ana": "ana", "development-boris": "boris"}
