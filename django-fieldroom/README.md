# django-fieldroom

The server's side of [Fieldroom](../README.md): declare what a native app may show, and what people may do with it.

**It isn't ready for use.** It serves what you declare and takes answers, but no app speaks to it yet. Nothing is published on PyPI, and names can
still change.

## Declare a resource

Add `"fieldroom"` to `INSTALLED_APPS` and write a `fieldroom.py` in your app. It's found by its name, like `admin.py`. This is
[the example's](../examples/inspections-server/jobs/fieldroom.py), without imports:

```python
class InspectionForm(forms.Form):
    result = forms.ChoiceField(choices=Inspection.Result.choices)
    notes = forms.CharField(required=False, max_length=1000, widget=forms.Textarea)
    photos = PhotosField(required=False, max_count=5)


@site.register
class MyJobs(Resource):
    key = "jobs"
    model = WorkOrder
    fields = ("asset_label", "due_at", "status")

    def get_queryset(self, request):
        return WorkOrder.objects.assigned_to(request.user)

    @Action(key="inspect", form=InspectionForm, offline=True)
    def inspect(self, request, job, cleaned_data):
        record_inspection(job=job, actor=request.user, **cleaned_data)
```

- **The model needs an immutable identity** such as
  `incarnation = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)`.
  Reserve it permanently at insertion. See [rollout](#incarnation-rollout-and-recovery).
- **Only named values and protocol metadata leave the server**, and only for the records that `get_queryset()` returns. Neither has a default.
- **The model needs a whole number that every write advances**, called `revision` unless you say otherwise. It keeps somebody from overwriting a
  change they haven't seen. That includes writes in the admin, `queryset.update()` and `bulk_update()`, which don't call `save()`.
- **The action calls your service**, which decides if the change is allowed. Raise a `ValidationError` for what the person can correct, and
  `PermissionDenied` for what they may not do. If the stored revision isn't higher afterwards, everything is undone.
- Raise an action's `version` when the same answers would mean something else.

`manage.py check` refuses what can't work.

People can do a declared action with every record they see. To refuse some, override `has_action_permission(request, record, action)`.

| | Supported now |
|---|---|
| Fields of records | Text, UUIDs, whole numbers up to 32 bits, booleans, dates, times, and choices. No relations. |
| Fields of forms | Text, choice, boolean and date, with one of Django's own visible widgets. Photos, with `fieldroom.PhotosField` |

A required form field that isn't in the table is an error. One that's optional is left out of the app, with a warning.

### Photos

`cleaned_data["photos"]` is a list of Django's uploaded files, for a `FileField` or whatever your service does with them. Until the command is accepted they're in a table of
Fieldroom's, and an upload whose command never comes is removed after a day. [Record 11](../docs/adr/0011-photos-go-before-their-command.md) says why.

- **Where you store them is up to you, and so is who may see them.** Django's `MEDIA_URL` usually lets anybody in who has the address.
  [The example](../examples/inspections-server/jobs/admin.py) shows them only in the admin.
- They're JPEG, PNG or WebP by their first bytes, and nothing more was checked. They may say where they were taken.
- Your web server has to let 5 MB through. nginx stops at 1 MB unless you set `client_max_body_size`.

## Serve it

Fieldroom has no login. Say how your project knows who's asking, and name that class in the settings:

```python
# project/native.py
from fieldroom import FieldroomSite


class Site(FieldroomSite):
    def authenticate(self, request):
        return user_for_token(request.headers.get("Authorization"))  # yours, None if there is none


# settings.py
FIELDROOM_SITE = "project.native.Site"

# urls.py
from fieldroom import site

path("fieldroom/", site.urls)
```

Don't go by a cookie there: these views have no CSRF protection. If your project keeps tenants apart, also override
`get_workspace(request)`, and choose its names for good.

**While you develop,** `FIELDROOM_SITE = "fieldroom.development.DevelopmentSite"` takes the tokens you list, such as
`FIELDROOM_DEVELOPMENT_TOKENS = {"development-ana": "ana"}`. They only work with `DEBUG`, apps are told that nobody really signed in, and
`manage.py check --deploy` refuses them. Whoever reaches the server and knows a name gets in, so only use made-up data.

[The protocol](../protocol/README.md) says what is served. A person gets 250 records of a resource at most, and an error above
that. Records are counted, not the rows that a join makes of them, so a scope doesn't need `distinct()`.

`get_queryset()` is checked with each request, and a mistake is an `ImproperlyConfigured`, which an app only sees as a 500:

- It returns a queryset of exactly the resource's `model`. A proxy is another model: if the resource names one, so does the queryset.
- It returns whole records, so no `values()`. Annotations, your own queryset classes and `select_related()` are fine.
- It isn't a slice or a union, because an action has to find one record in it.

Two things can't be checked. If you order by something that a record has several of, it's in the place of any one of them. And don't filter
by a window function in a scope that also joins several rows to a record, since a record could be missing then. `Exists()` avoids the join.

A command is done once, however often it's sent. Its receipt is stored in the same transaction as your change, so `migrate` adds a table.
[Record 14](../docs/adr/0014-command-intent.md) has the order in which things are checked. **Use PostgreSQL** where two people can change the same
record: SQLite can't lock a row.

## Test

`scripts/test-django.sh`, from the repository's folder, needs [uv](https://docs.astral.sh/uv/). It runs on Python 3.10 with Django 5.2, or on what you name:
`scripts/test-django.sh 3.14 6.1`.

On SQLite it skips the tests of commands that meet. To run them, name a PostgreSQL server where it may make a database:

```sh
docker run --rm -d -p 5432:5432 -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16
FIELDROOM_DB=postgresql PGHOST=localhost PGUSER=postgres scripts/test-django.sh
```

## Optional maintenance lab experiments

With Engineroom's request API registered first, import
`FromEngineroom` from `fieldroom.engineroom`. Declare the model, mobile
fields, resource key and a narrow mobile queryset as usual. Set
`offline = ("inspect",)` to reuse only that version 1 form and handler.
Supply a trusted request.workspace before discovery and execution.
The server checks permission again on submission. Keep manual actions for
forms whose cleaned values cannot be rebound, including native photo fields.
Installing this adapter registers nothing by itself.

The experimental browser script at `fieldroom/outbox.js` in Django static
files exposes `FieldroomOutbox(scope, stage, send)` as a class. Construct it
with `{name, workspace, account_id, resource}` from the original authenticated
context. Use a distinct stable database name per server, workspace, account
and resource. A legacy name string alone allows listing for recovery. Save one submission
per record with `await box.save(record, action, answers, file)`. After restart,
iterate `await box.list()` and call `await box.flush(item)` on retry.
The application supplies an idempotent stage callback returning no changes
to the answers and a send callback returning a Fieldroom receipt. Both must reject
failed requests. For a single Blob, omit `answers.photos` at save. The queue
computes its digest before saving and retains the original file until acceptance.
Send `row.body` to the stored resource, id and action on the original server. When
Django asks for missing attachments, reject with the parsed error body or an
error carrying `code: "attachments_missing"`. Flush stages the retained file
once more and retries the same envelope once. A changed answer, another
refusal or a lost response leaves the entry pending. Older staged rows that
already lost the file need an independently verified original if Django
requests another upload. Never substitute another photo.
Pass the original snapshot row to save. Keep its incarnation and revision unchanged. A retry sends the same command id. Only a matching acceptance clears it.

This experiment needs HTTPS or localhost, IndexedDB and Web Locks. The
browser can evict local data. The queue is unencrypted and does not manage
identity, logout or conflicts. Use synthetic data. The lab retries whole
uploads, with no partial byte resume. See the
[maintenance example](https://github.com/vvangelovski/django-roomkit/tree/main/examples/maintenance).

## Account lifetime upgrade

Pause traffic, drain in-flight requests and back up accounts, Fieldroom tables
and client stores together. Before applying `fieldroom.0003_account_rotation`:

- Confirm that Django users and Fieldroom tables share the database. The
  migration reads both. Split database deployments need a separately reviewed
  ownership mapping before upgrade. Audit custom user ids for the reserved
  `fr:` prefix and the 100-character limit. Resolve conflicts before migration.
- Audit any primary keys already reassigned to different people. Quarantine
  ambiguous receipts, photos and client queues before restoring access. The
  migration rotates known orphan keys from receipts and uploads. It cannot
  infer prior reuse of an occupied key or see a client-only draft.
- Run `python manage.py migrate` before restarting workers. Keep the rotation
  table with the accounts. This migration has no automatic reverse. Recover
  from a consistent backup with writes stopped if it fails.
- Use the opaque `account.id` and workspace returned by the server to select
  the client store. Never infer identity from username or reuse an old queue
  under a new id. Deleting the Django user through the ORM retires its key.
  Direct SQL, external identities and imports bypassing deletion must prevent
  key reuse. Invalidate sessions and finish outstanding requests before
  changing account ownership.

## Receipt and photo upgrade

Follow the rollout below, including irreversible migrations
`fieldroom.0004_receipt_incarnation` and, for inspections, `jobs.0004_transactional_photos`.
Deploy the [new envelope and lookup header](../protocol/README.md#commands)
together. Old receipt ids stay reserved with a null incarnation. Never infer
their target from today's row or backfill an intent from a retry. If commands
share an id, hold both for audit. Preserve all originals and their attachments.

Use one writable database for all resources sharing a command namespace.
Existing claims on other configured aliases are checked, but simultaneous
claims across databases cannot be serialized. Keep workspace ids stable and
never recycle them. Keep tenant and actor filters in `get_receipt_queryset`,
which defaults to the resource query. Include completed work only where
authorized. Current action permission still applies. Deletion history requires
explicit `has_deleted_receipt_permission` and an absent key. Inspections allows
the original scoped actor while that key is absent. A replacement blocks replay.

## Incarnation rollout and recovery

This is a breaking change to the unreleased v1 command envelope. The HTTP path stays the same.

1. Pause submissions and all job writers. Drain in-flight requests. Back up the database,
   receipts, attachments and client stores. Retire old server workers before resuming.
2. Run `python manage.py migrate` on each affected database (use `--database` for its alias).
   [Jobs migration 0003](../examples/inspections-server/jobs/migrations/0003_incarnation.py)
   assigns a separate UUID to each existing row, then enforces uniqueness and reserves the
   issued values. Verify the count, revision preservation, reservation coverage and triggers
   on a restored copy before rollout. Recheck triggers after SQLite table rebuilds.
   Keep the reservation table append-only for application writers. Never recycle identities
   when importing data. Custom resources need equivalent enforcement. The migration is
   irreversible. On failure keep writes paused and recover a consistent backup. After new
   writes begin, reconcile new receipts and reservations before any restore. Never reopen
   legacy writes against a database that may have reused keys.
3. Deploy the server and updated static assets. Refresh clients and fetch fresh snapshots
   for new work. No IndexedDB rewrite is needed. A legacy row or mismatched target stays
   in `box.list()` and blocks another submission for that id. Flush stops before staging
   or sending it. Keep the original account and workspace isolated.
4. For uncertain work, look up the original command id under its original account and
   workspace with the stored intent. Older claims require manual audit. A matching acceptance confirms only that
   past operation. A missing receipt cannot rule out an in-flight write. Preserve the row,
   answers and remaining files while an operator checks the original job and audit history.
   Never add a guessed UUID, edit a queued command, discard the queue or automatically
   copy answers to another job. After reconciliation, archive the original securely before
   clearing a resolved item. If another inspection is needed, have the user verify the
   current job and submit a new command with a fresh id. There is no automatic legacy
   recovery or cancellation endpoint.

The Rust example stores local drafts by opaque id. It has no server command queue.
Treat these drafts as unbound work during any future import.
