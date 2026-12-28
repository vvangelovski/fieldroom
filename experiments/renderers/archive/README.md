# The archived clients, B and C

[Record 7](../../../docs/adr/0007-keep-nsh-and-the-rust-core.md) chose A, NSH with the Rust core. The Flutter clients that it was compared
with stay as evidence, and as the way back. They are frozen: nobody fixes them, updates their packages or builds them for an ordinary
change. No default command and no CI job installs Flutter or Dart.

They were last built and measured at **`a1876c593ab97be02a0fa95e1b65ef9a1d4bfc99`**, which is in the history of `main`.
[The report](../../../docs/milestones/0-renderer-comparison.md) names the runs.

## What belongs to what

| Path | Part of | Now |
|---|---|---|
| `crates/`, `examples/inspections` | Fieldroom. The example is the client that gets new features | Maintained |
| `../nsh`, with `ext/experiment-nsh` | A | Maintained, for the scenarios and `make benchmark` |
| `../rust` | A and B: forms from a server, and the offline command | Maintained for A |
| `../fixtures`, `../server`, `../tests`, `../build.sh` | The harness that all three share | Maintained for A |
| `../bridge` | B | Frozen |
| `../dart_core` | C | Frozen |
| `../flutter`: `api`, `ui`, `app_b`, `app_c` | B and C | Frozen |
| `../change-cost`, `../install-flutter.sh` | The comparison, and the pin of Flutter 3.50.4 | Frozen |
| `workflows` | The three workflows of the comparison, as they were at that commit. GitHub doesn't run them from here | Frozen |

[`archive.json`](archive.json) has the frozen paths and a fingerprint of them. `make check` fails if one is gone or changed.

## Run the comparison again

Do it in a checkout of its own, at the commit where all three were known to build. It has its own `make compare`, and its own `.local`:

```sh
git worktree add ../fieldroom-study a1876c593ab97be02a0fa95e1b65ef9a1d4bfc99
cd ../fieldroom-study
make tools                  # downloads nsh, and Flutter with Dart, into that folder
make doctor CANDIDATE="a b c"
make compare                # or PLATFORM=android
git worktree remove --force ../fieldroom-study    # afterwards, from this checkout
```

Two tests are red there on purpose: R04-long for A and B, and R13 for B and C on macOS. The first was a defect of our core, and is fixed on `main`.

## Compare with today's core

This checkout can still build them, but only if you say so. It isn't tested any more, so expect to repair something:

```sh
make tools CANDIDATE="b c" ARCHIVED=1
make compare ARCHIVED=1
```

Without `ARCHIVED=1`, a command that names B or C stops before it does anything. It never runs A in their place. For numbers of A alone there's
`make benchmark`. Its report says that it measured one client, because it isn't a comparison.

## If a frozen file has to change

Normally it doesn't. If B or C comes back after [a review](../../../docs/adr/0007-keep-nsh-and-the-rust-core.md#when-to-look-again), move it out of the
archive in a pull request: take its paths out of `archive.json` and give it back its place in `tools/local/targets.py` and in CI.
