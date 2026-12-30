# 13. Retire the device account id when a Django user is deleted

Accepted for the local fix. Extends [receipts](0010-receipts.md) and
[photo ownership](0011-photos-go-before-their-command.md).

## Context

A new user with a previous user's primary key could retrieve a delete receipt and
consume a staged photo in the same workspace. Giving the job an incarnation
doesn't separate account lifetimes. Changing usernames is also legitimate.

## Decision

Keep the existing account id for uninterrupted accounts. When Django deletes
the configured user, rotate its key to a fresh UUID in the deletion transaction.
The rotation survives the user. A rollback reverses both changes. Return the
rotated id in manifests and snapshots and use it to scope receipts and uploads.
Workspace checks still apply. Use the same id throughout the request.

## Consequences

The rotation table must survive backups, restores and imports. Django signals
cover ORM deletion of the configured user. Direct SQL, replacing a person in
place, and external authentication lifecycle changes require host coordination.
Existing histories cannot tell whether an occupied key changed hands long ago.
See [migration guidance](../../django-fieldroom/README.md#account-lifetime-upgrade).
