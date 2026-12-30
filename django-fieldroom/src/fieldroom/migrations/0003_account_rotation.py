"""Keep a tombstone for retired account keys, including known orphans at upgrade."""

import uuid

from django.conf import settings
from django.db import migrations, models


def mark_orphans(apps, editor):
    alias = editor.connection.alias
    users = apps.get_model(settings.AUTH_USER_MODEL)._base_manager.using(alias)
    rotations = apps.get_model("fieldroom", "AccountRotation").objects.using(alias)
    for name in ("Receipt", "Attachment"):
        rows = apps.get_model("fieldroom", name).objects.using(alias)
        for key in rows.values_list("actor", flat=True).distinct().iterator():
            if key.startswith("fr:"):
                raise RuntimeError("Resolve reserved Fieldroom account ids before upgrading")
            if not users.filter(pk=key).exists():
                rotations.get_or_create(user_key=key, defaults={"generation": uuid.uuid4()})


class Migration(migrations.Migration):
    dependencies = [
        ("fieldroom", "0002_attachment"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="AccountRotation",
            fields=[
                ("user_key", models.CharField(max_length=100, primary_key=True, serialize=False)),
                ("generation", models.UUIDField(unique=True, editable=False)),
            ],
        ),
        migrations.RunPython(mark_orphans),
    ]
