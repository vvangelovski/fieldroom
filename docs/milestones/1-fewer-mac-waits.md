# Which changes have to wait for a Mac?

28 December 2026. It follows [the first measurements](1-faster-checks.md), and starts from `main` at `4d28f1f`.

**Is the merged client verified on macOS and Android? Pending.** The example app and the store for secrets passed on both. Signing in passed on macOS, and
[is open on Android](1-platform-gates.md#open-the-page-that-goes-away-on-android): in 3 of 9 runs the page went away once.

**Can a portable change be checked without GitHub's Macs? Yes, by the planner and in trials here.** No real pull request has done it yet, so there's no time for one.

## What main has shown

| | Revision | macOS | Android, emulator |
|---|---|---|---|
| The example: screens, package, killed and started again | [`b7b40b6`](https://github.com/vvangelovski/fieldroom/actions/runs/52353792130) | pass, at the third start. Twice no Mac came | pass |
| A draft that loads late: the field stays shut, and stored answers stay | `b7b40b6` | pass | pass, 7 of 7 screen tests. Failed before, at `c476959` |
| The scenarios with A | `b7b40b6` | pass | pass |
| The platform proofs | `b7b40b6` | pass | **failed once in `sign-out`, then passed.** Open |
| The core, Django and the experiment's Rust | [`c476959`](https://github.com/vvangelovski/fieldroom/actions/runs/52353700606) | | They ran on Linux, and passed |

All of this ran on GitHub. After `b7b40b6` only documents and tests of the proofs changed, so `main`'s next run chose only the proofs. [The other record](1-platform-gates.md) has each of their scenarios, and the steps
that a person did on their own Mac. `main` has no protection and no rules, so there's no required name that would be out of date.

## What the waits were

29 revisions of pull requests, up to `e1f64b4`, which was still running. Only 11 of them got an answer from each job.

| Observed | |
|---|---|
| First word: a failure, or the end of the quick checks | median 1.0 min, of 27 |
| Push to the last answer, where every job gave one | median 32.7 min, 9.5 to 71.7, of 11 |
| A Mac job was the last one | 5 of those 11 |
| Mac jobs | 46. 29 never started: GitHub gave up on 22 after about 15 minutes, and a newer push ended 7 |
| Three Mac jobs in one run or revision | None got all three Macs at the first try: `c83f375`, `2edfa5d`, `ef1b96e`, `0d635e9`, `45bdfe6`, and on `main` `c476959` and `b7b40b6` |

**A Mac that never comes costs more than a slow one.** Where a Mac was last, it added 2 to 48 minutes, and 7 in the median. One that doesn't come leaves the pull request without an answer until somebody starts it again.

What today's planner says about the same files is a **replay, not an observation**: 4 of 29 need no Mac, and of the 7 that didn't change how things are checked, 4 of 7.

| What asked for a Mac, replayed | Revisions |
|---|---|
| Only how things are checked: `tools/local`, `.github` | 11 |
| That, together with native work | 11 |
| Only native work: controls, drivers, the proofs | 3 |

So the two biggest causes are:

1. **Changes of the checks themselves.** They were being built then. They stay fully checked, but for one tool that only reads past runs and one that only a person starts. Neither would have changed a single row above.
2. **No Mac at GitHub.** No route changes that. It's a reason to ask for one less often.

**No revision was about portable Rust alone,** because the core had no such part. The numbers can't say how often it will help.

## What changed

- **The core has a portable part.** Reading a stored draft, and the words for each error, moved out of the store into `src/portable`. The app calls that code. What's public and what's stored stay as they were, and no lockfile changed.
- **It has a route of its own, with only `core`.** [What keeps it honest](../local-verification.md#which-change-needs-what) runs there.
- **A plan says which file asks for a Mac,** and how to repeat that job on one.
- **`result` no longer calls jobs "missing"** when GitHub gave nothing for a whole called workflow. It still fails.

## Trials

Made in a copy of the checkout and thrown away, on Linux in a container with 4 processors. **Synthetic, so they say nothing about how often it happens.**

| Change | What happened |
|---|---|
| The portable code gives an empty draft for a damaged row | `make fast` fails, in two tests. The plan has only `core` |
| The portable code gives a wrong version | `make fast` fails |
| Right again, with a changed comment | `make fast` passes in 8.2 to 8.3 s, 4 times. No Mac |
| The same, with a line in the bridge to NSH | `macos` and `scenarios / macos` are back, with the other platforms |
| Only a validator in Django | `django` |
| Only the Android driver | `scenarios / android`, `gates / android` |
| The shared controls | All three Macs |
| The store's schema | The example and A on every platform |
| A portable file that uses `std` | Doesn't compile without the store |

`tools/local/test_plan.py` has these routes, and also a file that moves in or out or is deleted, a job that was skipped although it was chosen, a planner that broke, and that nightly, manual and forced runs have all three Mac jobs.

## Should the three Mac jobs become one?

**Not now.** Seconds on GitHub's Macs, each once:

| | Example, `b7b40b6` | A, `b7b40b6` | Proofs, `2390768` |
|---|---|---|---|
| Builds of NSH from main's cache | yes | no | yes |
| Checkout, tools, cache, nsh | 62 | 25 | 46 |
| Build, and tests with it | 277 | 808 | 301 |
| Using the installed app | 71 | 195 | 164 |
| Whole job | 420 | 1041 | 527 |

- **One after the other would be slower and hardly cheaper.** The example and the proofs in one job: about 15 minutes instead of 9 for the longer one, and it saves about 1 of 16 runner minutes. An estimate from these numbers, not a run.
- **They share no package.** Each is another app with its own signature. What they share is the build of NSH, and A already starts from the example's.
- **It would mean one wait instead of three,** and that's the best argument for it, as no run got all three at once. But if that one Mac doesn't come, nothing is known. And the routes ask for all three only for the shared controls, NSH itself and the checks.
- Look at it again once ordinary changes often need all three. A's time with a full cache isn't known yet either.

**Waiting for the quick checks before asking for a Mac** wouldn't have saved anything: a quick check failed in one of the 29 revisions, and its Mac never started. Every good revision would have waited a minute more.

## Not shown

- The median under 5 minutes, and 90% without a Mac. They need ordinary pull requests.
- The first real change of only the portable part.
- `make fast` for a portable change on a Mac. Before, the core took 6.5 s there, without the portable step.
- A 32-bit phone. The portable tests run on 64 bits.

## Measure again

After 20 revisions of ordinary pull requests. The last argument leaves out what ran before this:

```sh
git fetch origin && python3 tools/local/ci_times.py 200 pull_request 2026-12-28T21:00:00Z
```

It has two tables, what happened and the replay, then the medians, the share without a Mac, and what asked for one. Native work counts too.
