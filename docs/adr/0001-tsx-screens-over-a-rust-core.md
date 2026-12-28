# 1. Screens in bundled TSX, over a core in Rust

Accepted, 28 December 2026.

## Context

NSH 0.11.1 runs apps written in TSX, apps written in Rust only, and TSX apps with Rust crates of their own. The design
starts with TSX and wants to revisit that after measuring the bridge.

## Decision

Take the third form. Three layers, each of which only knows the one below:

- `fieldroom-core` has everything that must be correct. It's plain Rust without NSH types, so its tests need no app.
- `fieldroom-nsh` translates. It exports typed functions to TSX with NSH's `#[native_module]`, and decides nothing.
- The screens are TSX, bundled with the app at build time.

## Why

- NSH generates the TypeScript declarations from the Rust signatures. A changed signature is a type error in the
  screen, so there's no second description of the bridge to keep up to date.
- In milestone 0 the bridge is one file of about 150 lines. The cost the design was worried about is small.
- A Django team that wants its own screen edits TSX, and can't break synchronization by doing so.

## Consequences

- The app contains a JavaScript engine (QuickJS) next to the Rust code.
- Building any app, even one that only changes a screen, needs a Rust toolchain, because the crate is compiled into it.
  That's at odds with "a Django developer needs no client code". The [roadmap](../../ROADMAP.md) has a prebuilt app for it.
- A Rust-only app remains possible, since the core wouldn't change.
