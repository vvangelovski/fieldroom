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
