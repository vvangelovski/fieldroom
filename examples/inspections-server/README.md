# Inspections, the Django side

An ordinary Django project: a dispatcher assigns work orders in the admin, and technicians inspect them.
[`jobs/fieldroom.py`](jobs/fieldroom.py) says what a native app gets. The data is synthetic, and the settings are only for development.

It serves the jobs of two technicians, Ana and Boris. [The app](../inspections) doesn't know it yet.

```sh
uv venv && uv pip install -e ../../django-fieldroom
.venv/bin/python manage.py migrate
.venv/bin/python manage.py demo               # made-up work orders for ana and boris
.venv/bin/python manage.py createsuperuser    # for the admin, on /admin/
.venv/bin/python manage.py runserver

curl -H "Authorization: Bearer development-ana" http://localhost:8000/fieldroom/v1/manifest
curl -H "Authorization: Bearer development-ana" http://localhost:8000/fieldroom/v1/resources/jobs

# For job 1 at revision 1, replace INCARNATION with its UUID from that snapshot.
# Use account.id from the manifest for ACCOUNT_ID and its workspace here.
# Send the identical command twice to repeat the receipt.
curl -H "Authorization: Bearer development-ana" -H "Content-Type: application/json" \
  -d '{"workspace":"default","account_id":"ACCOUNT_ID","command_id": "74f54bc7-a280-4f97-9da7-63d7d51908a8", "incarnation": "INCARNATION", "base_revision": "1", "action_version": 1, "answers": {"result": "pass"}}' \
  http://localhost:8000/fieldroom/v1/resources/jobs/1/actions/inspect

# A photo for job 2. Its command names the digest: "answers": {"result": "pass", "photos": ["<digest>"]}
curl -H "Authorization: Bearer development-ana" -T photo.jpg \
  "http://localhost:8000/fieldroom/v1/resources/jobs/attachments/$(sha256sum < photo.jpg | cut -d ' ' -f 1)"
```

The photos are in the admin, with their inspection. New photos live in the database. Keep legacy media private.

Before upgrading an existing deployment, follow [incarnation rollout and recovery](../../django-fieldroom/README.md#incarnation-rollout-and-recovery).

## Recovery checks

Follow the [account upgrade](../../django-fieldroom/README.md#account-lifetime-upgrade)
before migrating. Refresh open admin forms. A change requires both the original
incarnation and revision. If rejected, retain the edited text separately and
verify the current job before trying again.

Keep writes stopped during SQLite table rebuilds. Django's `migrate` command
reinstalls missing work order guards at post-migration time. Direct schema
editor calls and migration executors alone do not send that signal. Never
write between the rebuild and restoration. Verify both `jobs_immutable` and
`jobs_reserve` on a restored copy. If the check reports an unreserved identity,
stop and reconcile with the pre-migration backup. An already reused reserved
token cannot be detected from the current row alone.

## Photo recovery

Follow the [receipt upgrade](../../django-fieldroom/README.md#receipt-and-photo-upgrade).
Back up private media with the database. Migration 0004 retains existing file
names in the same column. Verify an old and a new photo through authorized
admin access. Restore both stores together if migration fails. Reconcile
later accepted writes before restoring an earlier backup.

New inspection bytes commit with the row. Outer rollback restores staging
and discards the new bytes. Retry the identical command. No storage cleanup
job is needed for these writes. Older rollbacks may have left orphan files.
Stop writers, inventory every storage consumer, check committed references,
pending uploads, backups and creation logs. Preserve anything shared or of
uncertain ownership. Only remove a proven orphan under exclusive control
after backup and a fresh reference check. Record the exact object version
and treat an already absent object as resolved. Never sweep by prefix or age.

From `django-fieldroom` with Django installed, run the focused SQLite checks
in separate processes.

```sh
export FIELDROOM_DB=sqlite PYTHONPATH=src:.
python -m django test --settings=tests.settings tests.test_hardening tests.test_recovery tests.test_incarnation tests.test_example
python -m tests.recovery_upgrade
python -m tests.upgrade_identity
```
