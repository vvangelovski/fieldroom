# Three offline inspectors, phase 1

Base e0da0fa. These are explicit research tests. The older sync_lab suite records
a pre-incarnation server and is unsuitable as an oracle for this checkout.

## Predictions recorded before running

Use design §6 and ADRs 10–12. One job, three devices with independent queues
for one account, one alternate actor and a second workspace. Sequential SQLite
test requests with synthetic actors injected at authentication. No real network,
locking or browser. Bound schedules by all six permutations of three sends and
six orders of three snapshot replies. Simulate partitions by withholding messages,
clock offsets of ±365 days and an offline interval of 90 logical days.

1. With permanent receipts and unique commands, the first visible authorized edit
   wins. Completion hides the job. Duplicates and retries have one effect.
   After healing, complete serial snapshots and matching receipts should converge
   on visibility and the winner. Losers keep answers. A client using wall time
   or last arrival may resurrect a removed job. An unscoped client may consume
   a delayed receipt after switching account. Break each guard separately.
2. An authorized deletion followed by same-key, same-revision replacement must
   reject old writes and deletes but allow fresh intent. A late old deletion
   receipt must leave the new job intact. Denial must precede target comparison.
   Remove incarnation validation in the model as a negative control.
3. Reopen a tiny synthetic SQLite queue through one upgrade. Preserve exact bytes,
   quarantine unbound work, never attach today's identity. Deliberately rebind one
   legacy edit to demonstrate the consequence. Test the actual server response.
4. Stage one fixture PNG. A late upload after consumption should leave no second
   effect. Advance server time in data only and trigger cleanup with another tiny
   upload. The original command should need its file again. Compare keeping bytes
   with dropping them on staging as the browser source suggests.
5. Probe weak assumptions independently. Recycled numeric account keys may merge
   histories after account deletion. Compare a different account key and workspace.
   Deliberately duplicate a command UUID under two different intents. Expect POST
   rejection, but receipt lookup alone may not identify which edit won.

Minimize policy failures by trying subsequences in increasing length, at most
six events. For endpoint observations replay reduced scenarios from isolated test
fixtures. Distinguish application policies, documented preconditions and actual
server outcomes. No production changes.

## Reduction predictions

Initial combined account turnover observed both prior history and staged media.
Separate the two. A delete receipt, account replacement under the old numeric id
and a lookup should suffice. For media, start with no receipt, retain only the
upload and replace the old account after its job is removed. A new job should
need a fresh upload under a distinct key, but may consume the old upload under
a recycled key. Use separate transactions for controls. Also deliver an actual
delayed reply across an account switch and re-fetch under each actor.

## Findings for review, ranked by consequence and evidence

Passing characterization tests reproduce the observations below. They deliberately
assert what happened. They are unsuitable as acceptance criteria for a future fix.

1. **High if account numbers can be recycled.** Django served a prior user's
   delete receipt to a successor with the same numeric key in the same workspace.
   Independently, the successor completed a new inspection with the prior user's
   staged PNG using its digest. Neither test needs a stale job identity. A different
   workspace got 404 or attachments_missing. A distinct user key did too.
   See test_recycled_account_receipt and test_recycled_account_media. Both
   commands._own_receipts and attachments._own use the workspace and stringified
   user primary key. Determine whether hosts guarantee permanent account keys
   across imports and restores. The example uses explicit synthetic reuse here.
   Authentication was injected. No conclusion about real account provisioning.
2. **High recovery risk, browser behavior unverified.** Stage, advance past
   retention, trigger cleanup with another upload, submit. Django returned
   attachments_missing. Keeping bytes enabled recovery. In the model discarding
   bytes on staging stranded the command. The experimental outbox.js flush
   clears row.photo and stores staged before send. Review against ADR 11 with
   a browser and the actual callback contract. A separate copy could change
   the outcome. A delayed duplicate PUT after acceptance recreated a staged
   object but replay still left one inspection and one attached file.
3. **Conditional reconciliation ambiguity.** Two intents with the same command
   UUID produce one accepted POST and one command_id_reused. GET returns the first
   receipt without identifying the answers. A model relying solely on id and
   scope falsely accepted the second intent. This requires violating unique
   command allocation, for example by rewriting a restored command. No ordinary
   UUID collision was observed. Review recovery policy, especially after rejection.

## What held

In all six send orders the winning notes belonged to the first sender. The other
two saw not_found and retained their local answers. Retry and repeated receipt
delivery left one effect. The simulated clients agreed on absence after the
partition healed and a complete later read arrived. This only establishes
visibility under serial reads, eventual delivery, stable scope and retained
receipts. It does not merge drafts. Snapshot absence is the simulated tombstone.
The API returns full projections and has no explicit tombstone feed.

The old delete receipt survived replacement. A stale delete and a stale edit
were rejected with stale_incarnation. A denied action returned not_allowed.
A separately reviewed fresh edit succeeded. Synthetic SQLite reopen retained
three envelopes byte for byte. Missing or inconsistent original identity stayed
held. Deliberately copying the new identity into legacy work caused a wrong-target
effect inside a rolled-back control. The server cannot recover the original intent
after this rewrite. This schema is only a model. The real server upgrade probe
is tests.upgrade_identity. Rust and browser queues were not exercised.

Shortest model witnesses within their input sequences, with edits already queued:

| Policy removed or broken | Events in order |
|---|---|
| Incarnation check | Delete, replace, send |
| Request order | Removal, older visible reply |
| Clock instead of request order | Removal after clock setback, older visible reply |
| Receipt scope | Switch user, deliver old acceptance |
| Photo retention | Stage, advance, other upload, submit |

Constant offset alone kept time order. Reordered reads on the server, simultaneous
transactions, auth, operating-system restart and actual elapsed months are outside
this experiment. Snapshot order checks assume the reads themselves are serialized.

## Reviewer replay

Run from the root with the preinstalled environment. For isolated cases append
a method to tests.night_api.ThreeDevices in the Django command instead of the
listed labels. Use test_recycled_account_media, test_recycled_account_receipt,
test_long_partition_and_late_upload or test_duplicate_uuid_lookup first.

```sh
set -e
export PATH=/runstate/home/tools/bin:$PATH FIELDROOM_DB=sqlite PYTHONDONTWRITEBYTECODE=1 RAYON_NUM_THREADS=1
(cd django-fieldroom && python -m unittest -v tests.night_traces)
(cd django-fieldroom && PYTHONPATH=src:. python -m django test --settings=tests.settings tests.night_api tests.test_incarnation tests.test_commands.AcceptedTests tests.test_photos.CommandWithPhotosTests)
(cd django-fieldroom && PYTHONPATH=src:. python -m tests.upgrade_identity)
(cd tools/local && python -m unittest test_plan.Routes.test_each_kind_of_change)
ruff check --config django-fieldroom/pyproject.toml django-fieldroom/tests/night*.py
ruff format --check --config django-fieldroom/pyproject.toml django-fieldroom/tests/night*.py
ruff check tools/local/test_plan.py
mypy --strict --cache-dir=/tmp/night-mypy django-fieldroom/tests/night_model.py django-fieldroom/tests/night_traces.py
git diff --check e0da0fa
```

The two fresh runs on Python with Django 5.2.20 passed four model tests, 34
Django cases including seven phase 1 cases, the server upgrade probe and the
route test. Ruff check and format passed on the three new modules. The route
file passed lint. A separate 120-column formatting check expanded to existing
lines in the route table and failed there, reproduced on the base version too.
Strict mypy covered the independent model and reducer tests. The Django harness
is untyped. No platform, performance or PostgreSQL claims.
