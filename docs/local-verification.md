# Building, testing and comparing on your own machine

One entry point, `make`, builds the apps, uses them as they'd be installed, and measures them. CI then checks the same
independently, on machines that you may not have. Nothing here is part of Fieldroom itself. It needs Python 3.9, Git and Make, and
`python3 tools/local <command>` works without Make.

## Every day

```sh
make doctor     # what this machine can build, and what's missing
make tools      # the pinned nsh, into this checkout
make verify     # before a push: what your change reaches, and nothing else
```

`make verify` looks at what differs from `origin/main`, committed or not. On a branch that stands on another one, name that one:
`make verify BASE=origin/the-other-branch`.

| You changed | It runs |
|---|---|
| Documents, or `tools/local` | Links, the table of CI jobs below, and the tools' own tests |
| The Django package, its example project, or the protocol | Its lints and tests, on the oldest and the newest Django. It needs [uv](https://docs.astral.sh/uv/) |
| One client | Its lints and tests, its build, and the installed app |
| `crates/`, or something else that's shared | The same for every app that uses it |
| A file that `REACH` in `tools/local/checks.py` doesn't know | Everything |

While you're working, run less:

```sh
make check CANDIDATE=example                               # formats, lints and fast tests, with the Rust core
make build-all CANDIDATE=a PLATFORM=android                # releases, in .local/artifacts
make test-installed CANDIDATE=example                      # builds if needed, installs, uses, kills and restarts
make test-installed CANDIDATE=a SCENARIOS="R02 R08"        # some of the experiment's scenarios
```

`PLATFORM` is `linux`, `macos` or `android`, and by default the machine's own. `CANDIDATE` is `example`, the app in `examples/inspections`,
or `a`, the [NSH client of the study](../experiments/renderers/README.md) with more scenarios. Without one, it's both. None of this needs, starts or
installs Flutter or Dart.

## Measurements

```sh
make benchmark                              # A on this machine
make benchmark PLATFORM=android             # in an emulator
make benchmark TRIALS=10 BUILDS=0           # more trials, without build times
```

It builds A, runs every scenario, takes a warm-up and five trials, and times the builds in a copy of the checkout. Run it for a decision about
performance, not for an ordinary change. The build times take longest, because each clean build compiles NSH. The report is
`.local/runs/<time>-benchmark/benchmark.md`, with every sample beside it. **It measures one client.** Compare it with another run on the same machine, and never
call it a comparison of the three. macOS and Android don't compare either, and an emulator says nothing about a phone's speed.

The Flutter clients, `b` and `c`, are [archived](../experiments/renderers/archive/README.md). `make compare`, or a command that names one of them, stops with an error and runs
nothing else instead. `ARCHIVED=1` allows it. The archive says how to repeat the comparison as it was.

## What the results mean

| | |
|---|---|
| `pass` | It ran, and it's fine |
| `fail` | It ran, and it isn't |
| `blocked` | This machine could do it, and something is missing. `make doctor` says what |
| `unsupported` | This machine can't do it at all, as macOS on Linux |
| `untested` | The platform's driver has no way to try it |
| `NOT HERE` | You didn't ask for it, and it wasn't checked. It names the CI job that does, if there is one |

A command succeeds only if everything that was asked of it passed. Otherwise it still writes its summary, and ends with an error. `make verify` leaves
out Android if the machine isn't ready for it, says so, and fails only if you asked for it with `PLATFORM=android`.

An app is only used again if it was built from the very sources that are there now. Each run compares the installed copy with what was
built, and the build's name with the one on the screen of A.

## On a Mac

- **Don't touch the Mac while it uses an app.** It moves the real pointer, types real keys, and overwrites the clipboard.
- The terminal needs Accessibility under System Settings > Privacy & Security, and Screen Recording for pictures. Without the second it goes on
  without them. Pictures are only of the app's own window. Nothing here changes a setting, or asks for one.
- For numbers that mean something, plug it in, turn low power mode off, and close what's busy. The report says if it wasn't so.
- Apps run from `.local/installed`, not from `/Applications`. Their data is in `~/Library/Application Support/org.fieldroom…`, where
  macOS puts it, and is removed afterwards. If a folder was there before, the run stops and leaves it alone.
- Xcode's command line tools are enough.

## Android

It makes a virtual device of its own in `.local/avd`, without Google Play, starts it empty and ends it. It refuses to run while a phone or another emulator
is connected, because the drivers use the device they find and erase apps on it. On Apple silicon the emulator and the packages are `arm64`.

It wants the Android SDK in `~/Library/Android/sdk` or `ANDROID_HOME`, with the parts that `make doctor PLATFORM=android` names, and a JDK, 17 or
newer. If your `JAVA_HOME` is an older one, leave it and link the other for this checkout: `ln -s <its JAVA_HOME> .local/jdk`.

## What it leaves behind

Everything is in `.local/`, which Git ignores, and in the ignored output folders of the builds. Delete `.local/runs` and
`.local/artifacts` whenever you like. It never clears the shared caches of Cargo or Gradle. Gradle and `adb` leave a process in the background, as they always do.

## Which CI job is which command

A job without a row here fails `make check`.

| Workflow | Job | Here | Only in CI |
|---|---|---|---|
| `ci.yml` | `core` | `make check CANDIDATE=example` | |
| `ci.yml` | `django` | `make verify` after a change to it, or `make check`. With [`FIELDROOM_DB=postgresql`](../django-fieldroom/README.md#test) also the tests of commands that meet | |
| `ci.yml` | `linux` | On Linux, `make check` and `make test-installed` with `CANDIDATE=example` | From a Mac, all of it: it needs GTK and a virtual display |
| `ci.yml` | `macos` | On a Mac, `make test-installed CANDIDATE=example` | From Linux, all of it. Always: macOS 15 and a fresh account |
| `ci.yml` | `android` | `make test-installed CANDIDATE=example PLATFORM=android` | The package for the other processor: x86-64 from a Mac, `arm64` from Linux |
| `renderers.yml` | `cores` | `make check CANDIDATE=a` | |
| `renderers.yml` | `android` | The two rows below | |
| `renderers.yml` | `macos` | On a Mac, `make benchmark BUILDS=0` | From Linux, all of it |
| `renderers-android.yml` | `build` | `make build-all CANDIDATE=a PLATFORM=android` | The other processor |
| `renderers-android.yml` | `installed` | `make benchmark PLATFORM=android BUILDS=0` | |
| `platform-gates.yml` | `session` | `cargo test` in `experiments/platform/session` | |
| `platform-gates.yml` | `macos` | On a Mac, [by hand](../experiments/platform/README.md) | From Linux, all of it. Always: a locked keychain, because that one can be thrown away |
| `platform-gates.yml` | `android` | [By hand](../experiments/platform/README.md), with an emulator | The package for the other processor |

## In a pull request

```
Local verification
- Revision: <commit>, clean or not
- Command and machine: make verify, macOS 15 on Apple silicon
- Result: <the last line, and what failed>
- Not checked here: <the NOT HERE lines>, and the job for each
- CI: pending, passed or failed
```

One line is enough for a small change.

## Changing this

`tools/local` calls the scripts that were there already: `scripts/install-nsh.sh`, the installed-app tests of the example, and the experiment's
`build.sh`, `installed.py`, `build_times.py` and `offline.py`. Versions are read from where they're pinned. If you add an app or change a command
of CI, change `INPUTS` in `targets.py`, `REACH` in `checks.py` and the table above in the same pull request.
