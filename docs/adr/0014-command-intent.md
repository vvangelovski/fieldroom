# 14. Reauthorize exact receipts and commit inspection bytes with the change

Accepted for the local fix. This updates [10](0010-receipts.md) and
[11](0011-photos-go-before-their-command.md) for unreleased v1.

An id alone can refer to another edit. Bind the submitted account and workspace
to the authenticated request. Fingerprint the entire command with its target
and return that digest on acceptance. Require it on lookup. Check the current
resource, action, actor scope, incarnation and permission again before returning
history. A completed record may leave the work list, so give the project a
separate scoped history query. Default to denying history for a deleted target.
Keep ambiguous older claims reserved. Availability after reassignment is secondary
to keeping the original result private. The digest provides correlation only.
Treat it as sensitive since answers may be guessable.

An external save can survive a surrounding rollback. Even a callback after commit
could fail after acceptance. For the small inspections example store new bytes
in the database alongside the inspection. Rollback then needs no file deletion
and a retry cannot overwrite an unrelated file. This increases database and backup
size. Preserve existing external references. See [recovery](../../examples/inspections-server/README.md)
and the [wire contract](../../protocol/README.md#commands).
