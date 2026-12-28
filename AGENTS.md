# Working on Fieldroom

For people and coding agents alike. [The design](docs/fieldroom-design.md) is the reference, the
[design review](docs/design-review.md) says where we depart from it, and [the roadmap](ROADMAP.md) what's next.

## Rules

1. **Never present something as working that wasn't run.** A platform is supported if the installed-app test ran on it, not because NSH
   supports it. What wasn't tried is written down as such. No fake data behind a real-looking screen without a label.
2. **Django decides.** Permissions and business rules are checked on the server, each time. The device only predicts.
3. **"Saved" means on the disk, "accepted" means that the server said so.** Never show either one early.
4. **Nothing is published by accident.** Fields and actions are named explicitly. An adapter never registers resources because it's installed.
5. **The layers only look down.** `fieldroom-core` has no NSH types. `fieldroom-nsh` decides nothing. Screens get no
   SQL, HTTP, paths or tokens. `django-fieldroom` imports integrations only in their adapters.
6. **No abstraction for one user.** Wait for the second.
7. **A departure from the design gets a [decision record](docs/adr/README.md)** in the same pull request.
8. A new dependency needs a reason in the pull request. So does each unsafe block, which the lints refuse now.

## The client

Rust + NSH is [the maintained client](docs/adr/0007-keep-nsh-and-the-rust-core.md). Build, debug and verify affected targets locally before an authorized
push. Use CI for independent verification and for platforms you don't have. Report skipped checks, and keep the acceptance criteria as they are.

- Features of the client go into `examples/inspections` and the crates. `experiments/renderers/nsh` is only the harness for scenarios and measurements.
- Don't run the archived Flutter comparison on ordinary changes. `make` refuses it without `ARCHIVED=1`, and [the archive](experiments/renderers/archive/README.md) stays as it is.
- Keep Rust independent of the renderer. `crates/fieldroom-core/tests/boundary.rs` checks what it depends on.
- What only decides, without a disk, a thread or a clock, goes into `crates/fieldroom-core/src/portable`. A change there [needs no Mac](docs/local-verification.md#which-change-needs-what).
  The app has to call that very code. Don't move something in to get around a check.
- A change to what we say about a platform needs evidence that somebody else can reproduce. An emulator isn't a phone, and an accessibility
  tree read by a test isn't a person with a screen reader.
- Until [both platform gates](docs/milestones/1-platform-gates.md) passed, no broad work on the client's features.

## Layout

| Path | What |
|---|---|
| `crates/fieldroom-core` | What a device stores. Plain Rust. `src/portable` is the same on every platform |
| `crates/fieldroom-nsh` | The bridge to NSH, and what TSX imports as `fieldroom-nsh` |
| `examples/inspections` | The example app, its screen tests and the installed-app tests |
| `django-fieldroom` | The Django package, imported as `fieldroom`, and its tests |
| `protocol` | What goes over the wire, with the examples that tests of every client and the server read |
| `examples/inspections-server` | The Django project that the tests use |
| `experiments/platform` | The two proofs: secrets, and signing in with the browser |
| `experiments/renderers` | The closed study. A is maintained as a harness, B and C are archived |
| `tools/local`, `Makefile` | Builds, tests and compares the apps on your machine |
| `docs/adr`, `docs/milestones` | Decisions, and what was shown on which platform |

## Commands

```sh
make fast               # while you work: seconds for Django and the core
make verify-changed     # before a push: all that the change needs, and what this machine can't check
make plan               # only says which checks those are, and why
make verify FULL=1      # everything that this machine can do
```

These are single commands behind them:

```sh
scripts/install-nsh.sh                                      # the pinned nsh, into .nsh-dist
cargo test -p fieldroom-core                                # seconds, needs nothing else
cargo test -p fieldroom-core --no-default-features          # only its portable part, without SQLite and std
cargo fmt --all && cargo clippy --workspace --all-targets
scripts/test-django.sh                                      # the Django package, with uv
uvx ruff@0.17.8 check --config django-fieldroom/pyproject.toml django-fieldroom examples/inspections-server
nsh check examples/inspections                              # the crate, and the screens' types
nsh test examples/inspections --target linux --headless     # or macos, android
```

- Linux needs `libgtk-4-dev` 4.14 or newer, and `xvfb`. The first build of the bridge takes minutes, because it
  compiles NSH. Set `CARGO_TARGET_DIR` to share it.
- **Always give `nsh test` a `--target`.** Without one, NSH gives the app no data folder, and every test of ours fails.
- An `nsh test` starts each app with an empty folder. That a draft survives a restart is only shown by the
  installed-app tests, `examples/inspections/tests/installed_*`. Each says at its top how to run it.

## Local verification before CI

Start with [the local workflow](docs/local-verification.md). `make doctor` says what this machine can do.

- While you work, run `make fast`. Before an authorized push, run `make verify-changed`: it checks, builds and tests every affected target that this
  machine has. `INCOMPLETE` means that something wasn't checked, so say what. For a change to an app, install and use the actual build (`make test-installed`).
- For a claim about feasibility or performance, measure on one machine (`make benchmark`), and say that it was one client.
- Fix what fails here before you push, and run the affected checks again. Don't push intermediate changes just to start CI. It's for
  independent verification, the platforms you don't have, and regressions. Keep its required checks as they are.
- Say what couldn't be checked, and which job covers it. Skipped, blocked and not run are never a pass. Report what still fails.
- [One table](docs/local-verification.md#which-change-needs-what) decides which checks a change needs, here and in CI: `ROUTES` in `tools/local/plan.py`. **New code needs a
  route and a case in `tools/local/test_plan.py`, in the same pull request.** Leave out a platform only if the code shows that it can't be affected. When unsure, take them all.
- Never give a workflow other than `ci.yml` its own trigger or path filter, and never make the job `result` milder to get a green run.
- A new target, or a changed build or CI command, changes its local equivalent, the guide and its table of jobs in the same pull request.
- Put the local evidence in the pull request. The guide has a short form for it.

## Tests

- A test of the store kills the process, or opens the file again. A mock of SQLite proves nothing.
- Wait for a text, not for a time, and not for the app to be quiet: a subscription is a task that never ends.
- Find controls by role and label, as a screen reader does. If that's hard, the screen needs work, not the test.
- A new kind of control also goes into the installed-app tests. NSH's own accessibility tree can look right while the
  platform's isn't.
- Tests of concurrency in Django run on PostgreSQL. SQLite ignores `select_for_update()`. [How to run them](django-fieldroom/README.md#test).
- Never skip a test to get a green run.

## Changes of the protocol

Change [the examples](protocol/README.md) first, in the same pull request as the code. A new member of an answer is fine. A new meaning
for an old one isn't.

## Migrations of the device's store

Never edit an entry of `MIGRATIONS` that was released. Add one, with a test that opens a store of the version before. Somebody's unsent
work may be in it.

## Style

Rust 2024, `rustfmt`, no Clippy warnings, and a doc comment on everything public. Comments say why. Short plain sentences in
documentation, and links instead of repetition. Small commits that each pass the tests, with a subject that says what changes.
