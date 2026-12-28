# 10. Only what was done gets a receipt

Accepted, 28 December 2026.

## Context

[The design](../fieldroom-design.md#server-guarantees) wants one receipt for each workspace, account and command, stored together with the change. It
leaves open what's stored for a command that was refused, and how the record is locked.

## Decision

In one transaction, in this order:

1. **Claim the id** by inserting the receipt. A second request with the same command waits here, and then gets the first one's receipt, or takes its
   place if the first one failed. This comes before every other question, because after the first time the record has usually moved on.
2. **Lock the record by its key alone,** and only then ask `get_queryset()`. PostgreSQL refuses to lock what a scope with `DISTINCT` or an outer
   join returns. And asked afterwards, the scope sees the reassignment that this had to wait for. If there was no row to lock, that's the end, even if one appears
   meanwhile.
3. Check the permission, the form's version, the revision and the answers. Call the project's method.
4. **Read the stored revision again. If it isn't higher than the one that was locked, undo everything** and answer 500. With the same one, the next
   command for it would be accepted too. With a lower one, so would an old command from when that number was used before. It may skip numbers.

**A refused command leaves no receipt.** Everything is undone, the claim too. The same command later gets the answer that's true then.

A `ValidationError` from the project's service becomes `invalid_answers`, and a `PermissionDenied` becomes `not_allowed`.

The receipt has a digest of the command, not its answers. It names the account and the record as text, so it outlives both.

## Consequences

- **What this guarantees ends here.** It's about the last revision of a record that still exists, after a command. Every other writer, such as the
  admin, a script or `queryset.update()`, has to follow the same rule by itself. If a record is deleted and its key is used again, its
  revisions start again too, and nothing here can tell.
- "No receipt" means "not done", and never "refused". Milestone 2 adds the receipt of a cancelled command, so that one can be given up safely.
- Receipts are in the database of the record they're about. A project that uses several has to migrate `fieldroom` in each.
- A service that rightly changes nothing still has to advance the revision.
- What a service does outside the database can happen twice, if the transaction fails afterwards. Use `transaction.on_commit()` or an outbox.
- Receipts are never deleted yet. That needs a longest age for retries first.
