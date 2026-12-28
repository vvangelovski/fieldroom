import os

from project.settings import *  # noqa: F403

ROOT_URLCONF = "web_urls"
if name := os.environ.get("FIELDROOM_WEB_DB"):
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": name}}
if name := os.environ.get("FIELDROOM_WEB_MEDIA"):
    MEDIA_ROOT = name
if name := os.environ.get("FIELDROOM_WEB_HOST"):
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, name]  # noqa: F405
