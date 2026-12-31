"""Backfill independently before enforcing uniqueness. Keep retired UUIDs reserved."""

import uuid

from django.db import migrations, models


def populate(apps, editor):
    jobs = apps.get_model("jobs", "WorkOrder").objects.using(editor.connection.alias)
    for pk in jobs.values_list("pk", flat=True).iterator():
        jobs.filter(pk=pk).update(incarnation=uuid.uuid4())


def protect(apps, editor):
    editor.execute("INSERT INTO jobs_issuedincarnation (token) SELECT incarnation FROM jobs_workorder")
    if editor.connection.vendor == "sqlite":
        editor.execute("""
            CREATE TRIGGER jobs_immutable BEFORE UPDATE ON jobs_workorder
            WHEN NEW.incarnation IS NOT OLD.incarnation OR NEW.id IS NOT OLD.id
            BEGIN SELECT RAISE(ABORT, 'immutable work order identity'); END
        """)
        editor.execute("""
            CREATE TRIGGER jobs_reserve AFTER INSERT ON jobs_workorder BEGIN
                SELECT RAISE(ABORT, 'invalid or reused incarnation')
                WHERE length(NEW.incarnation) != 32 OR NEW.incarnation GLOB '*[^0-9a-f]*'
                   OR EXISTS (SELECT 1 FROM jobs_issuedincarnation WHERE token = NEW.incarnation);
                INSERT INTO jobs_issuedincarnation (token) VALUES (NEW.incarnation);
            END
        """)
    elif editor.connection.vendor == "postgresql":
        editor.execute("""
            CREATE FUNCTION jobs_guard_identity() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'INSERT' THEN
                    INSERT INTO jobs_issuedincarnation (token) VALUES (NEW.incarnation);
                ELSIF NEW.incarnation <> OLD.incarnation OR NEW.id <> OLD.id THEN
                    RAISE EXCEPTION 'immutable work order identity' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        editor.execute("""
            CREATE TRIGGER jobs_guard AFTER INSERT OR UPDATE ON jobs_workorder
            FOR EACH ROW EXECUTE FUNCTION jobs_guard_identity()
        """)
    else:
        raise RuntimeError("Work order identity requires SQLite or PostgreSQL")


class Migration(migrations.Migration):
    dependencies = [("jobs", "0002_inspection_photo")]
    operations = [
        migrations.CreateModel(
            name="IssuedIncarnation",
            fields=[("token", models.UUIDField(primary_key=True, editable=False, serialize=False))],
        ),
        migrations.AddField("workorder", "incarnation", models.UUIDField(null=True, editable=False)),
        migrations.RunPython(populate),
        migrations.AlterField(
            "workorder", "incarnation", models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
        ),
        migrations.RunPython(protect),
    ]
