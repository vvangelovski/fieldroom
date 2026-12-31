# Building, testing and comparing on your own machine

One entry point, `make`, builds the apps, uses them as they'd be installed, and measures them. CI then checks the same
independently, on machines that you may not have. Nothing here is part of Fieldroom itself. It needs Python 3.9, Git and Make, and
`python3 tools/local <command>` works without Make.

## Every day

```sh
make fast                          # while you work: the cheapest checks of what you changed
make verify-changed                # before a push: all that your change needs, as far as this machine can
git push                           # then the job `result` of the pull request says if the rest is fine
```

The first time, `make tools` puts the pinned nsh into this checkout. `make doctor SCOPE=changed` says what's missing for what you changed, and nothing about the
rest: for a change to Django you need no Mac, no nsh and no Android.

| Command | What it does |
|---|---|
| `make plan` | Says which checks your change needs and why, and runs nothing. `JSON=1` is for programs |
| `make fast` | Lints and quick tests. It builds no app and opens no window, and lists what it left |
| `make verify-changed` | The whole plan. A check that this machine can't do is `blocked`, `unsupported` or `untested`, names its CI job, and then the end is `INCOMPLETE` |
| `make verify` | More: each app that your change reaches, on every platform that this machine has. `PLATFORM` and `CANDIDATE` choose others |
| `make documents` | Links, the table of jobs below, the frozen archive, and the tests of these tools |

`make plan` ends with the jobs that need a Mac: which file asks for each, and the command that repeats it on a Mac. The summary of a run in CI has the same. **"No job needs a Mac."** means
that nothing waits for one.

All of them compare with `origin/main`: commits, what's staged, what isn't, and new files. On a branch that stands on another one, name that one:
`make fast BASE=origin/the-other-branch`. `FULL=1` checks as if everything had changed.

For the Django package, `make verify-changed` also wants [PostgreSQL](../django-fieldroom/README.md#test), with `FIELDROOM_DB=postgresql`. Without, it runs the rest and
says `INCOMPLETE`, because only PostgreSQL shows what happens when two commands meet.

The Django CI job also tests existing SQLite databases and the browser queue. To repeat those checks locally from the repository root:

```sh
(
  cd django-fieldroom
  for probe in recovery_upgrade upgrade_identity; do
    uv run --no-project --isolated --python 3.12 --with-editable . --with 'django==5.2.*' python -m "tests.$probe"
  done
)
uvx playwright@1.66.1 install chromium
uv run --no-project --isolated --with playwright==1.66.1 python django-fieldroom/tests/browser_outbox.py
```

## Which change needs what

`ROUTES` in [`tools/local/plan.py`](../tools/local/plan.py) decides it, for `make` and for CI alike. There's no second list. The first line that fits a file counts, and several
files need all of theirs together. A moved file counts at its old and its new place.

| You changed | It needs, besides `documents` |
|---|---|
| Prose, or the archived clients | Nothing |
| The Django package or its example project | `django` |
| `protocol/` | `django`, `core` |
| Only the tests of `fieldroom-core` | `core` |
| Rust in `crates/fieldroom-core/src/portable` | `core` |
| Other code in `crates/`, `Cargo.toml` or `Cargo.lock` | `core`, the example on all three platforms, A on macOS and Android |
| `scripts/install-nsh.sh`, or the shared controls in `examples/inspections/src/ui` | The same without `core`, and the platform proofs on macOS and Android |
| The example's screens, or its other files | The example on all three platforms. For `src`, also A |
| One platform's driver or adapter | That platform's jobs that use it |
| `experiments/renderers`, `experiments/platform` | `scenarios`, or `gates` |
| `ci_times.py` in `tools/local`, or `by_hand.py` of the platform proofs | Nothing: no check runs them |
| Anything else in `tools/local`, `Makefile`, `.github` | Everything |
| **A file that no route knows** | **Everything** |

Everything is also the answer if the history to compare with is missing, or the event can't be read. If the planner itself breaks, `result` fails.

**Why most of the core needs three platforms, and its portable part none.** The core opens and writes the store, and the platforms differ in that.
[`src/portable`](../crates/fieldroom-core/src/portable/mod.rs) only decides, from what it's given: today, what a stored row means and how an error reads. The app and the tests call the same code. Three things
keep it that way, and `core` checks them on Linux:

- `cargo test -p fieldroom-core --no-default-features` builds it without SQLite and without `std`. A file, a thread or a clock doesn't compile there.
- `tests/boundary.rs` refuses code for one platform, files from elsewhere, and any dependency that compiles C.
- Everything beside that folder, `Cargo.toml` included, still needs all three platforms, and so does a file that moves in or out.

**To add something there,** give it plain values and take a plain decision back. What reads the disk, the network or the time stays outside and calls it. Reading the server's answers belongs there next.

**Why Django needs no app.** No client talks to `django-fieldroom` yet. What they'll share is `protocol/`, and the server's tests compare its answers with those examples, so
a change on the wire has to change them too. Once an app reads them, its lanes belong in the route of `protocol/`.

**New code needs a route.** Add a line to `ROUTES` and a case to `tools/local/test_plan.py` in the same pull request. A test fails for a file that no route knows.

**Two pull requests instead of one.** If a change has a decision and something native, the decision can go first: in `portable`, with its tests, and without a Mac. The second one makes the app use it, and gets
every platform. Do that only if each is right by itself, and main works between the two. Something that an app would do wrong until the second one lands stays in one pull request.

## Less, or something else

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

## CI

`ci.yml` starts for every pull request and every push to `main`. Its job `plan` runs the planner, the jobs that it chose run, and **`result` compares the two**: it
fails if a chosen job failed, was cancelled, was skipped or is missing, and if one ran that wasn't chosen. The other workflows are called by it. The summary of a
run has the plan with its reasons, and what each job did.

`main` has no required checks today. If you want one, require `result` and only that: the others are skipped when a change doesn't need them, and GitHub counts a skipped
job as passed.

Every night, and with **Run workflow** on the CI page, everything runs, on the tested commit's own sources: all platforms, the scenarios, both platform proofs, and the whole server and core.
Nothing cancels such a run. A failure there names its commit in the summary.

**If you don't trust the plan,** set the repository variable `FIELDROOM_CI_FULL` to `1`, under Settings > Secrets and variables > Actions > Variables. Every run is then a full one, without a change
of code. For one branch, use **Run workflow** with that branch. Here it's `FULL=1`.

**To repeat a native job that failed,** find its row below: the command there does the same on your machine. On GitHub, **Re-run failed jobs** starts only those again, on the same commit. That's for a job that
got no machine. If a test failed, find out why first, and say so also when the second try passes. If GitHub has no machine for one job of `scenarios` or `gates`, it gives `result` nothing for the
others either. The table then says "not given", and the run's page has them. `python3 tools/local plan --base <the commit it compared with>` shows the same plan.

**Caches.** The builds of NSH are only saved on `main`, and every branch starts from them. GitHub keeps 10 GB, and the five of them are about 8 GB, so one more kind of cache pushes another one out. A
branch that changes a lockfile builds what's new in each run.

`python3 tools/local/ci_times.py` shows how long past pull requests took, and what asked for a Mac. [The first measurements](milestones/1-faster-checks.md) are the baseline, and
[the second](milestones/1-fewer-mac-waits.md) are about the Macs.

### Which job is which command

A job without a row here fails `make documents`.

| Workflow | Job | Here | Only in CI |
|---|---|---|---|
| `ci.yml` | `plan` | `make plan` | |
| `ci.yml` | `documents` | `make documents` | |
| `ci.yml` | `core` | `make check CANDIDATE=example` | |
| `ci.yml` | `django` | `make verify-changed` after a change to it, or `make check`. With [`FIELDROOM_DB=postgresql`](../django-fieldroom/README.md#test) also the tests of commands that meet. Run the SQLite upgrade and browser commands above separately | |
| `ci.yml` | `linux` | On Linux, `make check` and `make test-installed` with `CANDIDATE=example` | From a Mac, all of it: it needs GTK and a virtual display |
| `ci.yml` | `macos` | On a Mac, `make test-installed CANDIDATE=example` | From Linux, all of it. Always: macOS 15 and a fresh account |
| `ci.yml` | `android` | `make test-installed CANDIDATE=example PLATFORM=android` | The package for the other processor: x86-64 from a Mac, `arm64` from Linux |
| `ci.yml` | `scenarios` | The rows of `renderers.yml` | |
| `ci.yml` | `gates` | The rows of `platform-gates.yml` | |
| `ci.yml` | `result` | `make verify-changed` ends the same way | What the other jobs did |
| `renderers.yml` | `cores` | `make check CANDIDATE=a` | |
| `renderers.yml` | `android` | The two rows below | |
| `renderers.yml` | `macos` | On a Mac, `make benchmark BUILDS=0` | From Linux, all of it |
| `renderers-android.yml` | `build` | `make build-all CANDIDATE=a PLATFORM=android` | The other processor |
| `renderers-android.yml` | `installed` | `make benchmark PLATFORM=android BUILDS=0` | |
| `platform-gates.yml` | `session` | `make verify-changed` after a change to `experiments/platform` | Linux's own store |
| `platform-gates.yml` | `macos` | On a Mac, [by hand](../experiments/platform/README.md) | From Linux, all of it. Always: a locked keychain, because that one can be thrown away |
| `platform-gates.yml` | `android` | [By hand](../experiments/platform/README.md), with an emulator | The package for the other processor |

## In a pull request

```
Local verification
- Revision: <commit>, clean or not
- Command and machine: make verify-changed, macOS 15 on Apple silicon
- Result: <the last line, and what failed>
- Not checked here: <the lines that aren't PASS>, and the job for each
- CI: pending, passed or failed
```

One line is enough for a small change.

## Changing this

`tools/local` calls the scripts that were there already: `scripts/install-nsh.sh`, the installed-app tests of the example, and the experiment's
`build.sh`, `installed.py`, `build_times.py` and `offline.py`. Versions are read from where they're pinned. If you add an app or change a command
of CI, change `INPUTS` in `targets.py`, `LANES` and `ROUTES` in `plan.py`, and the tables above in the same pull request. Workflows are checked with
[actionlint](https://github.com/rhysd/actionlint). Version 1.7.12 doesn't know [`jobs.<id>.result`](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#jobs-context) and says so six times.
