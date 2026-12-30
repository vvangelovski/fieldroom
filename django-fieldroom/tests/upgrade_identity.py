"""Run separately with python -m tests.upgrade_identity. Only touches temporary SQLite."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import django
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client

from . import settings as project


def upgrade():
    from django.contrib.auth import get_user_model
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage
    from fieldroom.models import Receipt
    from jobs.models import InspectionPhoto, IssuedIncarnation, WorkOrder

    from .test_api import DUE
    from .test_commands import COMMAND, RECEIPT

    executor = MigrationExecutor(connection)
    before = [node for node in executor.loader.graph.leaf_nodes() if node[0] not in ("jobs", "fieldroom")]
    before.append(("fieldroom", "0003_account_rotation"))
    before.append(("jobs", "0002_inspection_photo"))
    old = executor.migrate(before).apps
    user = old.get_model("auth", "User").objects.create(username="ana")
    for pk in (17, 18):
        old.get_model("jobs", "WorkOrder").objects.create(pk=pk, revision=17, due_at=DUE, technician_id=user.pk)
    legacy = default_storage.save("inspections/legacy.png", ContentFile(b"original"))
    inspection = old.get_model("jobs", "Inspection").objects.create(work_order_id=17, technician=user, result="pass")
    old.get_model("jobs", "InspectionPhoto").objects.create(inspection=inspection, file=legacy)
    old.get_model("fieldroom", "Receipt").objects.create(
        command_id=COMMAND["command_id"],
        workspace="default",
        actor=str(user.pk),
        outcome="accepted",
        resource="jobs",
        record_id="17",
        action="inspect",
        revision="18",
        fingerprint="0" * 64,
    )
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
    tokens = set(WorkOrder.objects.values_list("incarnation", flat=True))
    check = TestCase()
    check.assertEqual(len(tokens), 2)
    check.assertEqual(InspectionPhoto.objects.get().file.read(), b"original")
    connection.close()
    check.assertEqual(WorkOrder.objects.filter(revision=17, incarnation__in=tokens).count(), 2)
    check.assertEqual(set(IssuedIncarnation.objects.values_list("token", flat=True)), tokens)
    user = get_user_model().objects.get(pk=user.pk)
    with patch("fieldroom.development.DevelopmentSite.authenticate", return_value=user):
        response = Client().get(
            f"/fieldroom/v1/commands/{COMMAND['command_id']}", headers={"Fieldroom-Intent": RECEIPT["intent"]}
        )
        check.assertEqual(response.status_code, 404)
        check.assertIsNone(Receipt.objects.get().incarnation)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        settings.configure(**{key: getattr(project, key) for key in dir(project) if key.isupper()})
        settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(folder) / "lab.db"}}
        settings.ALLOWED_HOSTS = ["testserver"]
        django.setup()
        try:
            upgrade()
        finally:
            connection.close()
