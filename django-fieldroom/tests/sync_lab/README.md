# Offline sync research at 531841d

## Predictions before execution

Use one account, one job, two offline devices, serial requests in Django's SQLite test database.
Supply a synthetic user at authentication. No authentication or database race claims.
Use design §6 and ADRs 9–11 as independent expectations. Compare codes, effects and v1 examples.

* Two distinct commands based on 17 in either order should yield one inspection. Completion hides
  the job, so the loser expects not_found. A still-visible intervening write expects stale_revision.
  Reassignment must prevent a new effect but preserve an earlier receipt. Changed content under a
  successful ID should fail. Break the count oracle with a synthetic second effect.
* Deletion should refuse an old submission. Replacement with a new revision should conflict.
  Reusing both key and revision should expose ADR 10's identity gap, violating the stronger
  expectation that an offline edit never applies to another job.
* One fixture PNG, truncated by one byte then uploaded twice. Expect no partial staging,
  one staged object and one effect on replay. Revoke between upload and retry to test authority.
* One offline SQLite schema addition must preserve original command bytes on reopen.
  Simulate server form version 2. Old answers should survive refusal. A prior receipt should
  still win. Corrupt the migrated envelope as a control.
* Device model only. One complete post-write refresh after quiescence should align both
  projections with server scope despite duplicate replies, reversed arrival or opposing clock offsets.
  Assume serial snapshot reads, correlated requests, permanent receipts and eventual delivery.
  Incomplete reads cannot delete. Acceptance requires a matching receipt. Try removing freshness
  and receipt guards. Challenge serial reads with inverted server execution. Minimize failures by
  shortest failing subsequence in bounded traces of at most six deliveries. No wall-clock scheduling.

Additional boundary before probing. A delayed duplicate PUT after consumption might stage new
bytes even though POST replay cannot create another inspection. Check one such PUT and replay.
For a true duplicate-effect control inject one extra synthetic inspection after acceptance,
then require the normal one-effect predicate to reject it.

Final authority probe. Keep job and revision fixed, deny just the action for one submission,
then restore it. Expect not_allowed and no receipt, followed by success on explicit identical
resubmission. A delayed pre-commit receipt miss must never undo that success on the model.

Reduction checks. Remove the intermediate not_found and snapshot from replacement, leaving
delete, recreate, submit from a queued edit. Expect the same wrong-target effect. Reuse the
two real error responses from the photo/reassignment path in reverse order. A newer refusal
should remain current. A device correlating by command alone may regress to requesting upload.

## Observed in Django 5.2.20

Twelve explicit cases in api.py passed twice in fresh processes. They exercise Django's
test client, ORM and example service with a synthetic actor. The fixture checks cover
command and photo receipts, upload and missing responses, error status/code pairs and
the first snapshot record. The simulation covers only valid repair answers in this slice.

* Each offline submission order stored the first writer's notes exactly once.
  Completion removed the job from scope. The other edit got not_found and retained
  its local answers. A visible revision change gave stale_revision. Neither implies a merge.
* Reassignment after upload prevented acceptance. Denying the action kept the record
  visible with no actions. After denial the lookup returned 404. Explicit resubmission
  with restored authority succeeded. A changed payload under a successful ID failed.
  Replay after reassignment and form upgrade returned the historical receipt.
* A one-byte-short PNG failed without staging. Duplicate complete PUTs before acceptance
  left one staged object. Acceptance consumed it. A later duplicate PUT staged it again.
  POST replay left that object and one attached file. This is a retention risk within
  [ADR 11](../../../docs/adr/0011-photos-go-before-their-command.md). Cleanup was untested.
* A reopened synthetic SQLite queue preserved the original bytes. Django refused v1
  under a patched v2 action and accepted a separate v2 submission. In a separate
  lost-reply path the reopened queue stayed uncertain until receipt reconciliation.

## Design gaps and counterexamples

**Wrong target.** With an unsent job 17 edit at revision 17, delete the job, create
another job 17 at revision 17 for the same actor and submit. The replacement received
the inspection. No intervening read or refusal was necessary. Without replacement the
answer was not_found. With replacement revision 18 it was stale_revision. This confirms
[ADR 10](../../../docs/adr/0010-receipts.md)'s limitation. Stable non-reused identities
or a checked generation would be needed for stronger protection. Snapshot absence is
scope information. No explicit tombstone API was exercised.

**Model only.** Four pytest cases passed twice. For each of six orders per channel
we duplicate the first delivery and check all subsequences. Minimal means shortest
within the supplied trace. Last-arrival and local-time policies both revived the job
after removal at local time −100 followed by an older visible reply stamped +100.
An overwrite policy lost acceptance on receipt then missing-photo error. One foreign
receipt fooled an uncorrelated device. The effect check caught an injected second
inspection. Byte comparison caught an action version rewrite.

Under serial server reads, durable receipt availability, unique command IDs and eventual
complete refresh after writes stop, the highest complete request wins and both devices
agree on visibility. Receipt arrival dominates later errors. Pending edits need human
resolution. No claim of automatic draft convergence follows. Request order alone fails
when request 2 reads before revocation and request 1 reads after it. Deliver 1 then 2
and the job reappears until a third fresh read. For two real refusals delivered in
simulation, not_found then older attachments_missing regressed the command-only model.
An attempt number retained the refusal under serial execution. These counters assume
one uninterrupted device session.

No new violation of the tested Django contract was established. Parallel database
locking remains inconclusive. No services, authentication checks, real transport,
expiry, power loss, production migrations, Rust or installed client runs. Skew uses
synthetic stamps only. The queue holds one entry. No multi-account isolation claim.

## Explicit rerun from repository root

Research modules use the existing Django path route and explicit labels. No automatic
discovery or CI coverage is assumed. The finite permutation space needs no random generator.

```sh
export PATH=/runstate/home/tools/bin:$PATH PYTHONDONTWRITEBYTECODE=1 RAYON_NUM_THREADS=1
set -e
(cd tools/local && python -m unittest test_plan.Routes.test_each_kind_of_change)
(cd django-fieldroom && ruff check tests/sync_lab && ruff format --check tests/sync_lab && mypy --cache-dir=/tmp/lab-types --strict tests/sync_lab/model.py tests/sync_lab/store.py)
(cd django-fieldroom && python -m pytest -q -p no:cacheprovider tests/sync_lab/traces.py)
(cd django-fieldroom && FIELDROOM_DB=sqlite PYTHONPATH=src:. python -m django test --settings=tests.settings tests.sync_lab.api -v 1)
sha256sum django-fieldroom/tests/sync_lab/*.py protocol/v1/command.json protocol/v1/errors.json protocol/v1/photos.json protocol/v1/snapshot.json
```
