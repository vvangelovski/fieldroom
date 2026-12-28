# 5. Screens get no capabilities beyond a window

Accepted, 28 December 2026. Which HTTP client to use is open until milestone 1.

## Context

The design says that screens have no arbitrary SQL, HTTP or token access. NSH doesn't give that by default: an app whose
`nsh.json` has no `capabilities` lets its screens call any host and, on desktops, read the app's own data folder, which
is where the store is.

## Decision

- Every Fieldroom app declares `capabilities`, and grants its screens one window and nothing else. They then get neither
  `fetch` nor files. An empty declaration also refuses the window, on every desktop.
- A test in the example app tries both, and expects them to be refused.
- The core does its own HTTP, not through NSH.

## Why

NSH applies the same check to `nsh_core::fetch`. We can't refuse the network to screens and use NSH's client from
Rust. A core with its own client also stays free of NSH, and can be tested against a scripted server.

## Consequences

- Fieldroom has to choose an HTTP client and find out how it trusts certificates on Android, including those a company
  installs. NSH itself uses `ureq` on most systems and Java's client on Android. That's a sign that this isn't trivial.
- This separates screens from data by accident, not by force. Rust code in the app isn't sandboxed, so an app is as
  trustworthy as the crates it's built with.
- A project that needs a capability in a screen can declare it, and then it's visible in one reviewed file.
