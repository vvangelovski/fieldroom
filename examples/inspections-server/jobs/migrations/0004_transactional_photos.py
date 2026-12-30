"""Existing external names stay in the original column. No file operations during migration."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("jobs", "0003_incarnation")]
    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RenameField("inspectionphoto", "file", "legacy_file"),
                migrations.AlterField(
                    "inspectionphoto",
                    "legacy_file",
                    models.FileField(db_column="file", upload_to="inspections/", blank=True, editable=False),
                ),
            ],
        ),
        migrations.AddField("inspectionphoto", "content", models.BinaryField(null=True)),
        migrations.AddField(
            "inspectionphoto",
            "filename",
            models.CharField(max_length=100, blank=True, editable=False, default=""),
            preserve_default=False,
        ),
        # Rolling back the columns would destroy accepted photos.
        migrations.RunPython(migrations.RunPython.noop),
    ]
