# How long do a developer and CI wait?

Measured on 28 December 2026, before and after [one planner](../local-verification.md#which-change-needs-what) began to decide which checks a change needs.
**The local targets are met, except for the release package after a change in Rust. The two targets for CI are open:** they need real pull requests, and there are none yet.

[The next step](1-fewer-mac-waits.md) looks at the waits for a Mac alone, and gives the core a part that needs none.

| Measure | Target | Before | After | |
|---|---|---|---|---|
| Lints and formats of a change, warm | under 15 s | | 0.3 s for the core | observed, Mac |
| Tests of the core, warm | under 30 s | | 5.8 s | observed, Mac |
| Tests of Django, with everything ready | under 60 s | | 1.4 to 1.6 s, on Django 5.2 | observed, Mac, SQLite |
| All quick checks of a change to Django, warm | | 11.5 s, `make verify` | 1.9 s, `make fast` | observed, Mac. `fast` leaves out Django 6.1 and the tools' own tests |
| NSH app after a change in Rust | under 2 min | | **2 min 15 s to 2 min 25 s** | observed, Mac, the release package. Missed |
| NSH app after a change to a screen | under 2 min | | 0.4 s | observed, Mac |
| A pull request, from the push to the last job | median under 5 min | median 32.7 min, 9.5 to 71.7, of 17 | **pending** | |
| Routine changes without a Mac | at least 90% | 0 of 17 | **pending**. Replayed: 4 of 25 | |

## CI before

The last 25 revisions of pull requests, up to `2edfa5d`, all workflows together. 17 ran to an end, passed or failed. Seven were replaced or cancelled, and one was still running.

| | |
|---|---|
| Push to the last job that had a runner | median 32.7 min |
| Runner minutes | 22 to 152 for one that ran to an end |
| Waiting for a Linux runner | seconds, at most 0.7 min |
| macOS jobs | 35. **19 were cancelled before they got a runner.** GitHub gives up after 15 minutes, other times a new push came first |
| Waiting for a Mac, if one came | up to 10.4 min |
| Revisions that needed no native job, and started them all | 4 |

| Job of `ci.yml` | Passed | Median, min | Range |
|---|---|---|---|
| `core` | 29 | 0.8 | 0.6 to 1.1 |
| `django` | 18 | 0.3 | 0.2 to 0.6 |
| `linux` | 18 | 22.9 | 4.5 to 35.3 |
| `macos` | 11 | 30.4 | 5.8 to 43.6 |
| `android` | 15 | 32.7 | 10.5 to 44.4 |

These also count pushes to `main`. The experiment with the three clients ran in a workflow of its own, on pushes to its branch, and isn't in these numbers. After NSH was adopted, two revisions
ran to an end, with 96 and 152 runner minutes. That's too few to compare.

## Where the time went

1. **Native jobs for changes that can't reach an app.** `core` and `django` take a minute, and everybody waited for the rest.
2. **NSH compiled again and again.** In three cold `linux` jobs, 27 to 29 of 28 to 35 minutes were `nsh`, which is mostly the compiler. The same jobs with a whole cache:

| Job | With a whole cache | Without |
|---|---|---|
| `linux` | 5.4 min | 23.2, 28.1, 30.6 and 35.3 min |
| `macos` | 6.3 min | 26.7, 32.0 and 32.7 min |
| `android` | 11.1 min | 32.5 and 35.8 min, **with a cache that was only half there** |

These are the runs whose logs were read. The cache was often missing for three reasons. Each pull request saved copies of 2 GB that no other could use, and they pushed older ones out of GitHub's
10 GB. `main`'s own runs, whose caches everybody can use, were cancelled by the next push. And an Android job that was cancelled halfway saved 0.4 of 2.2 GB, which counted as a hit from then on.

## What changed

- The planner chooses the jobs, and `result` checks that they ran. [How it works](../local-verification.md#ci).
- Only `main` saves the big caches, each push to it runs to its end, and a half one isn't saved. The keys name the version of Rust.
- A starts from the example's cache. On Linux, in a container with 4 processors, one build each: the example took 560 s from nothing, and A 182 s after it.
- A's stored packages were found by a key without `Cargo.lock`. A change of only that file would have tested an old package.

## The replay

The planner's answer for the same 25 revisions, each as a whole pull request. **This is a prediction, not an observation.** 4 need no native job at all, all of them about Django. The other 21 need
one, and nearly all of those because they also changed CI or `tools/local`. This was the time when both were built. The 90% need a sample from ordinary work.

A routine change, for that count: any revision of an ordinary pull request, also one that needs native checks. Full runs, releases and tests of the planner itself don't count.

## The Mac

Apple M2 Pro, 12 cores, 16 GB, macOS 26.7.3, mains power. Rust 1.98.1, nsh 0.11.1, uv 0.13.8, Python 3.12.9. Revision `ec9f788`, and `main` at `25b50fe`. In a clone of its own, with an empty build
folder at first. The shared caches of Cargo, uv and nsh stayed as they were, so a new machine is slower. Other programs ran, with a load of mostly 2.5 to 6, so the build times may be high.

| Wall seconds | First | Then | Median |
|---|---|---|---|
| `make fast`, a change to Django | 6.6 | 1.80, 2.02, 1.88, 2.03, 1.78 | 1.9 |
| `make fast`, a change to the core's tests | 16.7 | 6.53, 6.57, 6.43, 6.52, 6.46 | 6.5 |
| `make verify` on `main`, the same change to Django | | 15.02, 10.58, 11.51 | 11.5 |
| `nsh package` for macOS | 296 | 0.82, 0.46, 0.54 without a change | 0.5 |
| after a comment in `fieldroom-core` | | 137, 145, 150 | 145 |
| after a comment in `fieldroom-nsh` | | 138, 135, 133 | 135 |
| after a comment in `App.tsx` | | 0.78, 0.43, 0.43 | 0.4 |
| A, after the example | 138 | | |

Not measured there: PostgreSQL, Android and a development build. No app was started.

## Still open

- **The package after a change in Rust.** NSH builds a release as one piece with full optimization, so a comment costs as much as a new feature. We didn't try another setting, because it would be another
  app than the one we ship. While you work, `nsh test` or `nsh dev` use a development build: on Linux, the seven screen tests with their build took 43 to 45 s after a change in the core.
- **Most of the core's code still needs all three platforms,** because it touches the store. [Its portable part](1-fewer-mac-waits.md) no longer does.
- **Macs at GitHub.** No plan makes one come sooner. When none comes, `result` fails, and the job has to be started again.
- **The core reads nothing of the protocol but ids and answers.** Its tests use those from the shared examples. The manifest, snapshots, errors and receipts are only checked in Django until the core has a reader.
- `android` failed on `main` from `25b50fe` on, with two screen tests about a draft that arrives late. Since `b7b40b6` it passes.

## Measure again

```sh
python3 tools/local/ci_times.py 100              # pull requests: tables, and the raw answers in .local/ci
python3 tools/local/ci_times.py 20 push          # main
make fast                                        # each run leaves its times in .local/runs/<time>-fast/summary.json
```

After about 20 revisions of ordinary pull requests, put the new median, the number of revisions and the share without a macOS job in the table above.
