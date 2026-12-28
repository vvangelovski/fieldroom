# Building, testing and comparing on your own machine

One entry point, `make`, builds the apps, uses them as they'd be installed, and measures them. CI then checks the same
independently, on machines that you may not have. Nothing here is part of Fieldroom itself. It needs Python 3.9, Git and Make, and
`python3 tools/local <command>` works without Make.

## Every day

```sh
make doctor     # what this machine can build, and what's missing
make tools      # the pinned nsh and Flutter, into this checkout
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
make build-all CANDIDATE="a c" PLATFORM=android            # releases, in .local/artifacts
make test-installed CANDIDATE=example                      # builds if needed, installs, uses, kills and restarts
make test-installed CANDIDATE=b SCENARIOS="R02 R08"        # some of the experiment's scenarios
```

`PLATFORM` is `linux`, `macos` or `android`, and by default the machine's own. `CANDIDATE` is `example`, the app in `examples/inspections`, or
one of the [clients that are compared](../experiments/renderers/README.md): `a` (NSH and Rust), `b` (Flutter and Rust) or `c` (Flutter and Dart).

## The comparison

```sh
make compare                                # a, b and c on this machine
make compare PLATFORM=android               # in an emulator
make compare TRIALS=10 BUILDS=0             # more trials, without build times
```

It builds the three, runs every scenario, takes a warm-up and five trials of each in turn, and times the builds in a copy of the
checkout. Run it for a decision about feasibility or performance, not for an ordinary change. The build times take longest, because each clean
build of A compiles NSH. The report is `.local/runs/<time>-compare/compare.md`, with every sample beside it.

Compare macOS with macOS and Android with Android. An emulator says nothing about a phone's speed.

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
built, and the build's name with the one on the screen of a, b and c.

## On a Mac

- **Don't touch the Mac while it uses an app.** It moves the real pointer, types real keys, and overwrites the clipboard.
- The terminal needs Accessibility under System Settings > Privacy & Security, and Screen Recording for pictures. Without the second it goes on
  without them. Pictures are only of the app's own window. Nothing here changes a setting, or asks for one.
- For numbers that mean something, plug it in, turn low power mode off, and close what's busy. The report says if it wasn't so.
- Apps run from `.local/installed`, not from `/Applications`. Their data is in `~/Library/Application Support/org.fieldroom…`, where
  macOS puts it, and is removed afterwards. If a folder was there before, the run stops and leaves it alone.
- A needs Xcode's command line tools. B and C need all of Xcode.

## Android

It makes a virtual device of its own in `.local/avd`, without Google Play, starts it empty and ends it. It refuses to run while a phone or another emulator
is connected, because the drivers use the device they find and erase apps on it. On Apple silicon the emulator and the packages are `arm64`.

It wants the Android SDK in `~/Library/Android/sdk` or `ANDROID_HOME`, with the parts that `make doctor PLATFORM=android` names, and a JDK, 17 or
newer. If your `JAVA_HOME` is an older one, leave it and link the other for this checkout: `ln -s <its JAVA_HOME> .local/jdk`.

## What it leaves behind

Everything is in `.local/`, which Git ignores, and in the ignored output folders of the builds. Delete `.local/runs` and
`.local/artifacts` whenever you like. It never clears the shared caches of Cargo, Pub or Gradle. Gradle and `adb` leave a process in the background, as they always do.

## Which CI job is which command

A job without a row here fails `make check`.

| Workflow | Job | Here | Only in CI |
|---|---|---|---|
| `ci.yml` | `core` | `make check CANDIDATE=example` | |
| `ci.yml` | `django` | `make verify` after a change to it, or `make check`. With [`FIELDROOM_DB=postgresql`](../django-fieldroom/README.md#test) also the tests of commands that meet | |
| `ci.yml` | `linux` | On Linux, `make check` and `make test-installed` with `CANDIDATE=example` | From a Mac, all of it: it needs GTK and a virtual display |
| `ci.yml` | `macos` | On a Mac, `make test-installed CANDIDATE=example` | From Linux, all of it. Always: macOS 15 and a fresh account |
| `ci.yml` | `android` | `make test-installed CANDIDATE=example PLATFORM=android` | The package for the other processor: x86-64 from a Mac, `arm64` from Linux |
| `renderers.yml` | `cores` | `make check CANDIDATE="a b c"` | |
| `renderers.yml` | `android` | The two rows below | |
| `renderers.yml` | `macos` | On a Mac, `make compare BUILDS=0` | From Linux, all of it |
| `renderers-android.yml` | `build` | `make build-all CANDIDATE="a b c" PLATFORM=android` | That C builds after Rust was removed, and the other processor |
| `renderers-android.yml` | `installed` | `make compare PLATFORM=android BUILDS=0` | |
| `renderers-build-times.yml` | `time` | `make compare` | |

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
