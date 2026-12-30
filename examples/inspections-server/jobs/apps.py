"""SQLite table remakes discard triggers outside Django's model state."""

from django.apps import AppConfig
from django.db import connections, router, transaction
from django.db.models.signals import post_migrate


class JobsConfig(AppConfig):
    name = "jobs"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        post_migrate.connect(restore_identity_guards, sender=self)


def restore_identity_guards(sender, using, apps=None, **kwargs):
    apps = apps or sender.apps
    connection = connections[using]
    if connection.vendor != "sqlite":
        return
    try:
        job = apps.get_model("jobs", "WorkOrder")
        ledger = apps.get_model("jobs", "IssuedIncarnation")
    except LookupError:
        # This migration target predates job identities.
        return
    if not router.allow_migrate_model(using, job):
        return
    with transaction.atomic(using=using), connection.cursor() as cursor:
        cursor.execute("""
            SELECT count(*) FROM sqlite_master WHERE type='trigger' AND tbl_name='jobs_workorder'
            AND name IN ('jobs_immutable', 'jobs_reserve')
        """)
        if cursor.fetchone()[0] == 2:
            return
        reserved = ledger.objects.using(using).values("token")
        if job.objects.using(using).exclude(incarnation__in=reserved).exists():
            raise RuntimeError("Unreserved work order identity. Audit the database before reopening writes.")
        # Same invariants as jobs.0003. Never seed the ledger again from potentially reused identities.
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS jobs_immutable BEFORE UPDATE ON jobs_workorder
            WHEN NEW.incarnation IS NOT OLD.incarnation OR NEW.id IS NOT OLD.id
            BEGIN SELECT RAISE(ABORT, 'immutable work order identity'); END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS jobs_reserve AFTER INSERT ON jobs_workorder BEGIN
                SELECT RAISE(ABORT, 'invalid or reused incarnation')
                WHERE length(NEW.incarnation) != 32 OR NEW.incarnation GLOB '*[^0-9a-f]*'
                   OR EXISTS (SELECT 1 FROM jobs_issuedincarnation WHERE token = NEW.incarnation);
                INSERT INTO jobs_issuedincarnation (token) VALUES (NEW.incarnation);
            END
        """)
