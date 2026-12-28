"""The tests use the example project, so that the example is known to work."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "examples/inspections-server"))

from project.settings import *  # noqa: E402, F403

# Most tests are about requests that are refused, and Django writes a line or a traceback about each.
LOGGING = {"version": 1, "disable_existing_loggers": False, "loggers": {"django.request": {"level": "CRITICAL"}}}

# The photos of the tests stay in memory.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
