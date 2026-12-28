# 3. One thread owns the store

Accepted, 28 December 2026.

## Context

The design promises that somebody can close the app as soon as it says "Saved on device". A form saves on each key,
from a thread that also draws the screen.

## Decision

- One thread owns the SQLite connection. Requests reach it through a channel, in the order they were made.
- SQLite runs in WAL mode with `synchronous=FULL` and `fullfsync=ON`. A save is only answered after its commit.
- The schema has a version. A store written by a newer app is refused, not guessed at.
- SQLite is compiled into the app.

## Why

- NSH's own way to do blocking work is a pool of threads. Two saves could then be stored in the wrong order, and the
  older text would win.
- WAL's usual companion, `synchronous=NORMAL`, can lose the last commits when the power goes. `fsync` on Apple's
  systems doesn't make the drive write its cache, which is what `fullfsync` is for.
- A commit's error must reach the person. With `INSERT … RETURNING`, SQLite would commit when the statement is reset,
  where the error is easy to miss, so the transaction is explicit.
- The system's SQLite differs with each Android version, and its features with it.

## Consequences

- Each key press waits for the disk, but on the store's thread. We haven't measured what that costs on a slow phone. If
  it's too much, saves of the same draft can be merged while one is running, without a change to the promise.
- A long read would hold up saves. The design's limit of 250 jobs keeps reads short.
- The tests kill a process while it saves. They can't cut the power, so that part rests on SQLite's documentation.
