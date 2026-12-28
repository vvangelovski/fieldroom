from django.apps import AppConfig
from django.core import checks
from django.utils.module_loading import autodiscover_modules


class FieldroomConfig(AppConfig):
    name = "fieldroom"
    label = "fieldroom"
    verbose_name = "Fieldroom"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from .checks import check_sites
        from .sites import site

        checks.register(check_sites)
        # Imports each app's fieldroom.py, as the admin does with admin.py. What it doesn't register stays private.
        autodiscover_modules("fieldroom", register_to=site)
