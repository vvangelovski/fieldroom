# 2. One exact NSH version

Accepted, 28 December 2026.

## Context

NSH moves very fast. v0.11.0 came on 23 December 2026 and v0.11.1 on the 26th. Two days later its main branch
differed from v0.11.1 in 1,604 files. Its [compatibility promise](https://github.com/longbridge/nsh/blob/v0.11.1/website/docs/compatibility.md)
is about TSX apps that were already built. We found no such promise for the Rust crates, which `fieldroom-nsh` is made of.

## Decision

Pin `nsh-core` to exactly `=0.11.1`, and use the `nsh` command of the same release. Its archives are checked against a
SHA-256 that's in this repository, not one downloaded beside them. An upgrade is a pull request of its own, which changes
both at once and has to pass the installed-app tests on every platform we claim.

## Why

Cargo would take 0.11.2 for `"0.11"`, and the crate and the command have to agree on the bridge between them.
A Git revision after 0.11.1 would give us fixes sooner, and problems nobody released yet.

## Consequences

- Only `fieldroom-nsh` and the app need changes for an upgrade. That's a reason to keep `fieldroom-core` free of NSH.
- We hear about breaking changes when we choose to. Someone has to choose to, so the roadmap has it at each milestone.
- `nsh-oauth2` 0.3.0 needs nsh-core 0.9, so it can't be used with this version. See the
  [design review](../design-review.md#sign-in).
