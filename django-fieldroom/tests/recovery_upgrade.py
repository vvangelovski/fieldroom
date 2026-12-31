"""Reopen a populated SQLite upgrade and simulate a later table rebuild."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import django
from django.conf import settings
from django.core.management import call_command
from django.db import IntegrityError, connection, models, transaction
from django.db.migrations.executor import MigrationExecutor

from . import settings as project


def run():
    from django.contrib.auth import get_user_model
    from fieldroom.models import AccountRotation
    from jobs.models import WorkOrder

    from .test_api import DUE

    check = TestCase()
    executor = MigrationExecutor(connection)
    before = [node for node in executor.loader.graph.leaf_nodes() if node[0] != "fieldroom"]
    before.append(("fieldroom", "0002_attachment"))
    old = executor.migrate(before).apps
    old.get_model("auth", "User").objects.create(pk=7, username="current")
    for actor in ("7", "8"):
        old.get_model("fieldroom", "Attachment").objects.create(
            actor=actor, workspace="default", digest="1" * 64, content=b"test"
        )
    call_command("migrate", interactive=False, verbosity=0)
    connection.close()
    check.assertEqual(list(AccountRotation.objects.values_list("pk", flat=True)), ["8"])
    current = get_user_model().objects.get(pk=7)
    job = WorkOrder.objects.create(technician=current, due_at=DUE)
    token = job.incarnation
    job.delete()
    live = WorkOrder.objects.create(technician=current, due_at=DUE)
    with connection.schema_editor() as editor:
        extra = models.IntegerField(default=0, null=True)
        extra.set_attributes_from_name("fixture")
        editor.add_field(WorkOrder, extra)
    call_command("migrate", interactive=False, verbosity=0)
    connection.close()
    with check.assertRaises(IntegrityError), transaction.atomic():
        WorkOrder.objects.filter(pk=live.pk).update(incarnation=token)
    with check.assertRaises(IntegrityError), transaction.atomic():
        WorkOrder.objects.create(technician=current, due_at=DUE, incarnation=token)
    WorkOrder.objects.create(technician=current, due_at=DUE)
    with connection.cursor() as cursor:
        cursor.execute("DROP TRIGGER jobs_reserve")
    WorkOrder.objects.create(technician=current, due_at=DUE)
    with check.assertRaisesRegex(RuntimeError, "Unreserved"):
        call_command("migrate", interactive=False, verbosity=0)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        settings.configure(**{key: getattr(project, key) for key in dir(project) if key.isupper()})
        settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(folder) / "test.db"}}
        django.setup()
        try:
            run()
        finally:
            connection.close()
