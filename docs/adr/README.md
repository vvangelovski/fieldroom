# Architecture decision records

One file per decision that would be costly to reverse. A record isn't edited once it's accepted, except for its
status: a later record replaces it. A pull request that departs from [the design](../fieldroom-design.md) comes with a record.

| Record | Decision | Status |
|---|---|---|
| [0001](0001-tsx-screens-over-a-rust-core.md) | Screens in bundled TSX, over a core in Rust without NSH types | Accepted |
| [0002](0002-pin-nsh.md) | One exact NSH version for the command and the crate | Accepted |
| [0003](0003-one-thread-owns-the-store.md) | One thread owns SQLite, and "saved" means on the disk | Accepted |
| [0004](0004-subscriptions-are-callbacks.md) | Subscriptions are a callback and a function that stops them | Accepted |
| [0005](0005-screens-get-no-capabilities.md) | Screens get a window, but no network or files, so the core brings its own HTTP | Accepted, HTTP client open |
| [0006](0006-server-package-boundaries.md) | The HTTP API stays in the Django package, without integrations as dependencies | Accepted |
| [0007](0007-keep-nsh-and-the-rust-core.md) | Keep NSH and the Rust core, and prove sign-in before milestone 1's client | Accepted, [one proof open on Android](../milestones/1-platform-gates.md) |
| [0008](0008-what-a-resource-has-to-say.md) | A resource names its model, and its revision isn't one of its fields | Accepted |
| [0009](0009-protocol-rules.md) | The server refuses what it doesn't know, and an app ignores it | Accepted |
| [0010](0010-receipts.md) | Only what was done gets a receipt | Accepted |
| [0011](0011-photos-go-before-their-command.md) | Photos are uploaded one by one, and named by their digest | Accepted |
| [0012](0012-record-incarnations.md) | Commands identify one lifetime of a record | Accepted for the local fix |
| [0013](0013-account-lifetimes.md) | Retire the account id on Django user deletion | Accepted for the local fix |
| [0014](0014-command-intent.md) | Reauthorize exact receipts and commit inspection bytes with the change | Accepted for the local fix |
