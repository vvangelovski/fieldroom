from django.apps import AppConfig
from django.conf import settings
from django.core import checks
from django.db.models.signals import post_delete
from django.utils.module_loading import autodiscover_modules


class FieldroomConfig(AppConfig):
    name = "fieldroom"
    label = "fieldroom"
    verbose_name = "Fieldroom"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from .accounts import retire_user
        from .checks import check_sites
        from .development import check_deployment, check_tokens
        from .sites import site

        post_delete.connect(retire_user, sender=settings.AUTH_USER_MODEL, dispatch_uid="fieldroom.retire_user")
        checks.register(check_sites)
        checks.register(check_tokens)
        checks.register(check_deployment, deploy=True)
        # Imports each app's fieldroom.py, as the admin does with admin.py. What it doesn't register stays private.
        autodiscover_modules("fieldroom", register_to=site)
