# 12. Bind commands to a single lifetime of a record

Accepted for the local fix, 30 December 2026. Amends [10](0010-receipts.md).

## Context

An inspection queued for job 17 at revision 17 was accepted after deletion and recreation
of another job with that same pair. A higher revision on ordinary edits cannot distinguish
two lifetimes. The historical reproducer belongs to commit 60c929f.
[Regression tests](../../django-fieldroom/tests/test_incarnation.py) now require refusal.

## Decision

Add a required incarnation UUID to every resource model, snapshot row and command in
[unreleased v1](../../protocol/README.md). Capture it with the original values and keep it
unchanged through upload, recovery and replay. A lazy second read by key could pick up
the replacement, so snapshot queries load the fields together.

The server checks scope and action authority before comparing the locked incarnation,
then checks the form version and revision. A different incarnation stops the operation
even if its revision matches. Deleting the original is allowed. Replacing it within the
action rolls back. The receipt fingerprint includes the incarnation, so an exact retry
can return history after deletion without acting on another row.

## Consequences

The inspections project reserves each issued UUID permanently, including after deletion.
Its triggers protect inserts and updates on SQLite and PostgreSQL. Other host projects
must enforce the same invariant across all writers. Field shape checks alone cannot
guarantee it. Storage grows by one reservation per created job. Keep reservations across
restores and preserve triggers through later schema changes.

This breaks legacy submission. No current snapshot can prove which lifetime an old
answer described. Keep ambiguous work for review. See [rollout and recovery](../../django-fieldroom/README.md#incarnation-rollout-and-recovery).
