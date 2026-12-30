"""NULL keeps legacy ids reserved without authorizing ambiguous replays."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("fieldroom", "0003_account_rotation")]
    operations = [
        migrations.AddField("receipt", "incarnation", models.UUIDField(null=True, editable=False)),
        migrations.RunPython(migrations.RunPython.noop),
    ]
