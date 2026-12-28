# Three clients, one form from a server

The experiment behind [the renderer comparison](../../docs/milestones/0-renderer-comparison.md). It decides nothing by itself,
and nothing outside this folder needs it, except the opt-in workflow `renderers.yml`.

| | Screen | Core |
|---|---|---|
| A | `nsh/`, TSX in NSH | `crates/fieldroom-core`, unchanged |
| B | `flutter/ui` in `flutter/app_b` | the same, through `bridge/` |
| C | `flutter/ui` in `flutter/app_c` | `dart_core/`, Dart with Drift |

`rust/` is what A and B share beyond the drafts: the form's loader and the offline command. `flutter/api` is what B and C share: the
interface, and the contract tests that both run. [The decisions made on the way](DECISIONS.md).

## Build one

```sh
./install-flutter.sh ~/flutter-3.50.4    # for B and C, then add its bin to PATH
../../scripts/install-nsh.sh             # for A
./build.sh c macos my-build              # a, b or c. linux, macos or android
```

A needs a stable Rust, B the Rust that `bridge/rust/rust-toolchain.toml` says, C none.

## Test

```sh
python3 tests/installed.py macos c /Applications/renderer_c.app results              # everything
python3 tests/installed.py android b build.apk results R02 R08                       # some of it
dbus-run-session -- xvfb-run python3 tests/installed.py linux a <unpacked folder> results measure

(cd dart_core && dart test)                    # C's core
(cd bridge && dart test)                       # the same contract against fieldroom-core
(cd rust && cargo test)
(cd flutter/ui && flutter test)                # the Flutter screen, with a scripted store
(cd nsh && nsh test . --target linux --headless) # the NSH screen, with the real one
python3 tests/offline.py results/offline.json rust/target/debug/commands
```

The installed-app tests erase the data of the experiment's own apps (`org.fieldroom.renderer…`), and nothing else. They start the form's
server on 127.0.0.1:8765. On macOS the terminal needs Accessibility under Privacy & Security, on Linux see `tests/device_linux.py`, and
Android has to be an emulator without Google Play.

## Regenerate what's generated

```sh
cargo install flutter_rust_bridge_codegen --version 2.13.0 --locked
(cd bridge && flutter_rust_bridge_codegen generate)     # after a change of bridge/rust/src/api.rs
(cd dart_core && dart run build_runner build)           # after a change of the tables
```

The generator, the Dart package and the crate have to be the same version, 2.13.0.
