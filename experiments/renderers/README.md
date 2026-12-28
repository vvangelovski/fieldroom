# Three clients, one form from a server

The experiment behind [the renderer comparison](../../docs/milestones/0-renderer-comparison.md). The study is closed:
[record 7](../../docs/adr/0007-keep-nsh-and-the-rust-core.md) chose A. **B and C are [archived](archive/README.md)**, and nothing here builds them by
default. A stays as the harness for the scenarios below, until [the example](../../examples/inspections), where new features go, covers them.

| | Screen | Core |
|---|---|---|
| A | `nsh/`, TSX in NSH | `crates/fieldroom-core`, unchanged |
| B | `flutter/ui` in `flutter/app_b` | the same, through `bridge/` |
| C | `flutter/ui` in `flutter/app_c` | `dart_core/`, Dart with Drift |

`rust/` is what A and B share beyond the drafts: the form's loader and the offline command. `flutter/api` is what B and C share: the
interface, and the contract tests that both run. [The decisions made on the way](DECISIONS.md).

## Build one

```sh
../../scripts/install-nsh.sh             # for A
./build.sh a macos my-build              # linux, macos or android
```

A needs a stable Rust. For B and C, see [the archive](archive/README.md).

## Test

```sh
python3 tests/installed.py macos a "/Applications/Renderer A.app" results            # everything
python3 tests/installed.py android a build.apk results R02 R08                       # some of it
dbus-run-session -- xvfb-run python3 tests/installed.py linux a <unpacked folder> results measure

(cd rust && cargo test)
(cd nsh && nsh test . --target linux --headless) # the NSH screen, with the real one
python3 tests/offline.py results/offline.json rust/target/debug/commands
```

The archived parts have tests too: `dart test` in `dart_core` (C's core) and in `bridge` (the same contract against `fieldroom-core`), and
`flutter test` in `flutter/ui`.

The installed-app tests erase the data of the experiment's own apps (`org.fieldroom.renderer…`), and nothing else. They start the form's
server on 127.0.0.1:8765. On macOS the terminal needs Accessibility under Privacy & Security, on Linux see `tests/device_linux.py`, and
Android has to be an emulator without Google Play.

## Regenerate what's generated, for B and C only

```sh
cargo install flutter_rust_bridge_codegen --version 2.13.0 --locked
(cd bridge && flutter_rust_bridge_codegen generate)     # after a change of bridge/rust/src/api.rs
(cd dart_core && dart run build_runner build)           # after a change of the tables
```

The generator, the Dart package and the crate have to be the same version, 2.13.0.
