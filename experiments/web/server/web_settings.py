import os

from project.settings import *  # noqa: F403

ROOT_URLCONF = "web_urls"
if name := os.environ.get("FIELDROOM_WEB_DB"):
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": name}}
