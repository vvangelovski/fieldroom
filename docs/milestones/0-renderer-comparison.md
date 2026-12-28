# Milestone 0: NSH or Flutter, Rust or Dart?

**Stay with A, NSH and Rust, for now, and prove storage for secrets and sign-in before building on it.** All three clients keep the main promise: an
installed app takes a changed form from the server without a build, and has it again offline after it was killed. But A is the only one whose platform passed every gate we could
test. Its one failure is a defect of our own core, and small. A screen in Flutter can reach the network and the store's file, which [record 5](../adr/0005-screens-get-no-capabilities.md) forbids, and Flutter tells macOS's
screen reader too little. C, Flutter with Dart, is close and has real advantages: one language, short clean builds, and ready packages for what NSH lacks. NSH is ten
weeks old, which is the best reason to doubt this. No phone and no listening person was part of the study, so the recommendation is provisional.

**For a Django developer** nothing depends on the choice. With each of the three, they install one app, change labels, order and choices on the server, and see the
change after a reload. They need no Flutter, no Rust and no SDK. A new *kind* of control needs a new version of the app, from us.

The proposal is [record 7](../adr/0007-keep-nsh-and-the-rust-core.md). Accepted records are unchanged.

## What was compared

| | Screen | Core | Compare it for |
|---|---|---|---|
| **A** | TSX in NSH 0.11.1 | `fieldroom-core` in Rust, unchanged | |
| **B** | Flutter 3.50.4 | the same, through flutter_rust_bridge 2.13.0 | A and B: the renderer and its bridge |
| **C** | the same Flutter widgets | Dart 3.14.4, Drift 2.36.0, SQLite | B and C: the core |

All of it is in [`experiments/renderers`](../../experiments/renderers/README.md), with [the decisions made on the way](../../experiments/renderers/DECISIONS.md). It starts from `301461d`,
the head of [PR #1](https://github.com/vvangelovski/fieldroom/pull/1), and changes nothing of it.

## The form changes, the app doesn't

Fill in the form, change it on the server, reload, choose the new option, kill the app, turn the server off, start it again. The label ends
in a number that the test makes up after the app was installed, and the app's digest is the same before and after.

From left to right: form A, form B from the server, form B offline after the kill.

**A, NSH and Rust, Android and macOS**

![Client A on Android with the three forms](0-renderer-comparison/android-a.jpg)
![Client A on macOS with the three forms](0-renderer-comparison/macos-a.jpg)

**B, Flutter and Rust, Android and macOS**

![Client B on Android with the three forms](0-renderer-comparison/android-b.jpg)
![Client B on macOS with the three forms](0-renderer-comparison/macos-b.jpg)

**C, Flutter and Dart, Android and macOS**

![Client C on Android with the three forms](0-renderer-comparison/android-c.jpg)
![Client C on macOS with the three forms](0-renderer-comparison/macos-c.jpg)

Each result's JSON has the build id, the package's SHA-256, the process, the label and the request that the server saw, under `R08`.

## Scenarios on the installed apps

The same script drives all three through each platform's accessibility tree, with real keys and clicks. *Gap* means that the screen could do
what record 5 forbids.

| | macOS A | macOS B | macOS C | Android A | Android B | Android C | Linux A | Linux B | Linux C |
|---|---|---|---|---|---|---|---|---|---|
| R01 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R02 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R03 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R04 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R05 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R06 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R07 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R08 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R09 | pass | pass | pass | pass | pass | pass | pass | pass | pass |
| R10 | – | – | – | pass | pass | pass | – | – | – |
| R11 | pass | pass, with a [workaround](#what-failed-and-why) | pass, with a [workaround](#what-failed-and-why) | pass | pass | pass | pass | **fail** | **fail** |
| R12 | pass | **gap** | **gap** | pass | **gap** | **gap** | pass | **gap** | **gap** |
| R13 | pass | **fail** | **fail** | pass | pass | pass | pass | pass | pass |
| R04-long | **fail** | **fail** | pass | **fail** | **fail** | pass | **fail** | **fail** | pass |
| offline | pass | pass | pass | pass | pass | pass | pass | pass | pass |

| | What it does |
|---|---|
| R01 | A new app has an empty form, for both jobs |
| R02 | Saved, killed, started: the same draft |
| R03 | Killed before "saved": the older or the newer text, never less than what it called saved |
| R04 | Typing before the first read is done |
| R05 | Opened and closed 100 times, no observer left |
| R06 | Two jobs, nothing crosses |
| R07 | A save fails, is shown, and works again |
| R08 | Forms A to F, killed and offline |
| R09 | Only the keyboard |
| R10 | A finger on Android's keyboard, turning, resuming |
| R11 | Names, roles and states for a screen reader |
| R12 | What a screen can reach |
| R13 | The limit of 1,000 characters |
| R04-long | Ours, not the brief's: the store is locked for longer than it waits, while it's opened |
| offline | One command: queued, killed, sent, the answer lost, killed, sent again |

### What failed, and why

- **Accessibility of Flutter on macOS.** The engine leaves out a text field's name, and also its text until somebody has been in the field. After a restart
  a screen reader would find an empty field without a name, while the draft is on the screen. We put a group with both around it, on macOS only,
  and that's what R11 passes with. The engine also doesn't report which button or choice has the focus, so R09 goes by what the keys do. We have nothing against that. Whether VoiceOver
  can still be used takes a person.
- **R11 in Flutter on Linux.** After the server changes the order of the fields, the screen changes and the order for a screen reader doesn't.
- **R04-long with the Rust core, so A and B.** If the store can't be opened within 5 seconds, `DraftStore` stays broken until the app starts again, and "Save
  again" can't help. What was typed stays on the screen, and nothing is called saved. That's a defect in `fieldroom-core`, small to fix, and worth it if Rust stays.
  Dart didn't have it, because opening an existing store there needs no write lock. That's luck, not a property of the language.
- **R13 in Flutter on macOS.** All four pasted texts were cut correctly. Then an accent and an `e` should give é, as on a Mac's US keyboard. The accent stayed alone, the `e` went into the engine's own hidden text
  field, and [the app said "Saved on device"](0-renderer-comparison/macos-b-composing.jpg). NSH got é from the same keys. The accessibility tree is always on in our tests, so we don't know whether it also happens without a screen reader.
- **R12 in Flutter.** See [isolation](#isolation).

Earlier rounds failed more often, nearly always because of the tests' own drivers. Their results are in [`first-rounds`](0-renderer-comparison/first-rounds).

## The offline command

One command with fake receipts, once in Rust for A and B and once in Dart for C. **13 of 13 cases pass in both, and both write the same outcomes, byte for
byte.** The cases: a lost answer, a repeated ID with other answers, an old revision, revoked access, another account, a receipt that isn't there *yet*, and a kill
between the server's answer and our note of it. That was [the harness](../../experiments/renderers/tests/offline.py). The row "offline" above is the same on installed apps.
It shows that both languages can do it. It isn't a synchronization engine.

## Isolation

We put a file into the app's folder and a page on 127.0.0.1, and let a test screen try to reach both, and the store.

| | NSH | Flutter, B and C |
|---|---|---|
| The network | Refused at run time, `ERR_ACCESS_DENIED` | **Reached** |
| A file of the app | Refused at run time | **Reached** |
| The store's file | Refused at run time | **Reached** |
| What keeps a screen in its place | NSH, by the capabilities the app declares | Our own discipline, and reviews |
| What stays possible | Everything the app's own Rust code can do | Everything |

This is a loss compared with record 5, not a detail. We found no equivalent in Flutter: Dart code in one app has one set of rights. **B or C would need the
maintainer's explicit yes.** For it speaks that a prebuilt client has only our screens in it, and that forms are data: no code, templates, addresses or expressions
come from a server, and what isn't known is refused. Against it speaks every future screen written by somebody else.

## Measurements

Release builds. Each table is from one machine, one client after the other. Don't compare across tables. Raw samples are in [`raw`](0-renderer-comparison/raw).

### Build time

Seconds, median and range. macOS 15.8.3 on 3 virtual cores of Apple silicon, Android x86-64 on 4 cores. The first build includes the downloads of
packages, not of the SDKs. [Run 52273478757](https://github.com/vvangelovski/fieldroom/actions/runs/52273478757).

| | A | B | C |
|---|---|---|---|
| macOS, first | 787 | 219 | 72 |
| macOS, clean, n=3 | 759 (708–825) | 163 (159–172) | 69 (68–74) |
| macOS, a label in the screen, n=5 | **0.9** (0.9–2.3) | 43 (34–47) | 47 (43–49) |
| macOS, a comment in the core, n=3 | 205 (202–232) | 29 (27–41) | 44 (41–45) |
| Android, first | 663 | 254 | 50 |
| Android, clean, n=3 | 649 (648–654) | 84 (80–87) | 43 (42–43) |
| Android, a label in the screen, n=5 | **3.3** (3.3–3.4) | 31 (31–33) | 32 (32–33) |
| Android, a comment in the core, n=3 | 210 (209–210) | 8 (7–34) | 31 (30–33) |

A compiles all of NSH once, then only packs the changed TSX. During development, Flutter has hot reload and NSH its own reload. We didn't measure those.

### Size

Bytes of the package as it's downloaded, without debug symbols, and megabytes when installed.

| | A | B | C |
|---|---|---|---|
| Android arm64, `.apk` | 13,607,674 | 20,380,041 | 19,298,545 |
| Android x86-64, `.apk` | 14,553,847 | 21,798,788 | 20,606,364 |
| Android x86-64, installed | 44.7 MB | 21.4 MB | 20.3 MB |
| macOS, installed | 21.4 MB | 92.6 MB | 89.4 MB |
| Linux, installed | 25.8 MB, and the system's GTK | 27.0 MB | 25.2 MB |

On macOS, Flutter packs its engine for Intel and for Apple silicon by default. We didn't check how much of the difference that is.

### Starting, saving and memory

**macOS 15, a virtual Mac with 3 cores, physical footprint**

| | A | B | C |
|---|---|---|---|
| Start to a restored form, median (range), n=10, ms | 234 (214–290) | 312 (274–390) | 310 (287–358) |
| First start after installing, ms | 236 | 338 | 310 |
| Edit to stored, median / p95, n=100, ms | 2.6 / 4.0 | 2.1 / 3.1 | 3.4 / 5.1 |
| Edit to shown as saved, median / p95, ms | 16.9 / 20.5 | 16.7 / 19.5 | 16.7 / 20.2 |
| Memory: idle, after 100 edits, after 100 openings, MB | 16 / 17 / 28 | 39 / 45 / 48 | 40 / 46 / 43 |
| Edits lost | 0 | 0 | 0 |

**Android 14 emulator, x86-64, AMD EPYC, PSS**

| | A | B | C |
|---|---|---|---|
| Start to a restored form, median (range), n=10, ms | 2463 (1423–2973) | 2651 (2130–3441) | 2135 (1592–3333) |
| First start after installing, ms | 3,851 | 3,324 | 1,585 |
| Edit to stored, median / p95, n=100, ms | 13.3 / 52.3 | 37.2 / 113.0 | 39.5 / 135.6 |
| Edit to shown as saved, median / p95, ms | 34.4 / 83.7 | 77.6 / 155.1 | 72.3 / 157.5 |
| Memory: idle, after 100 edits, after 100 openings, MB | 40 / 50 / 55 | 77 / 88 / 93 | 78 / 90 / 94 |
| Edits lost | 0 | 0 | 0 |

Six runs on Android differ a lot, because a shared machine draws in software: medians to start were 1,703–2,605 ms for A, 1,817–2,847 for B and 1,659–2,413 for C. So **starting and saving say little about the order of the three there.** Memory is stable: Flutter took 93 to 96 MB after 100 openings in every run, NSH 55 to 63.

**Linux, a virtual display without a graphics card, resident memory**

| | A | B | C |
|---|---|---|---|
| Start to a restored form, median (range), n=10, ms | 168 (163–205) | 239 (211–262) | 253 (228–272) |
| First start after installing, ms | 198 | 224 | 247 |
| Edit to stored, median / p95, n=100, ms | 1.3 / 1.7 | 5.9 / 18.8 | 19.1 / 43.4 |
| Edit to shown as saved, median / p95, ms | 17.1 / 17.7 | 21.0 / 32.3 | 31.9 / 58.2 |
| Memory: idle, after 100 edits, after 100 openings, MB | 177 / 178 / 182 | 252 / 254 / 260 | 256 / 257 / 267 |
| Edits lost | 0 | 0 | 0 |

**Dropped frames are unmeasured.** The emulator draws in software and the Macs are virtual, so a number from there would say nothing about a phone.

### Code

Lines without blank ones and comments.

| | A | B | C |
|---|---|---|---|
| Screens | 387, and 97 from the example | 668 | the same 668 |
| Interface and start | – | 74 | 74 |
| Bridge | 190 Rust | 197 Rust, 130 Dart | none |
| Core: drafts | 287 Rust | the same 287 | 513 Dart, both together |
| Core: forms and commands | 549 Rust | the same 549 | |
| Build configuration | 43 | 53 for the bridge | – |
| Generated and checked in | – | 4,119 | 971 |
| Languages | TSX, Rust | Dart, Rust | Dart |

What Flutter generates for its platform projects isn't counted. It's the same for B and C.

### What a change costs

- **Form A to form B:** one JSON file on the server. No client, no build, with any of the three.
- **A new kind of control:** [one file and 13 lines in A, two files and 11 lines in B and C](../../experiments/renderers/change-cost/README.md), and no change of a core. Then a new version of the app.
- **How long a person needs** for that, or to find out why a save failed: unmeasured. All three show the reason on the screen, without the text that was typed.

## What a pilot needs from the platform

Read, not run, except for packaging and accessibility. No secret was stored in an experiment, so all of this stays open.

| | NSH 0.11.1 | Flutter |
|---|---|---|
| Tokens in the system's store | Nothing found. We'd write it for each platform | [flutter_secure_storage](https://pub.dev/packages/flutter_secure_storage) 11.2.0: Android, iOS, macOS, Linux, Windows. macOS needs an entitlement |
| Sign-in in the browser, PKCE | `nsh-oauth2` 0.3.0 wants `nsh-core` 0.9, so not with our version | [flutter_appauth](https://pub.dev/packages/flutter_appauth) 13.3.0: Android, iOS, macOS. Not Linux or Windows |
| Camera and barcodes | `nsh-extra` has a camera for Android and iOS. No barcodes found | [camera](https://pub.dev/packages/camera) for Android and iOS, [mobile_scanner](https://pub.dev/packages/mobile_scanner) for macOS too |
| New screens without a new app | Signed TSX over the air | None. The form's description is all that can change |
| Age | 0.1.0 on 17 October 2026, and 19 releases up to 0.11.1 on 26 December | Several years of stable releases |

None of these protects the database with the drafts. It isn't encrypted in any of the three.

## The gates

| Gate | A | B | C |
|---|---|---|---|
| Drafts survive, edits keep their order, jobs don't mix | macOS, Android: pass (R02 to R07). R04-long fails | the same | macOS, Android: pass |
| The installed app takes a changed form and has it offline | pass on both (R08) | pass on both | pass on both |
| Keyboard and touch | pass on both (R09, R10) | pass on Android. macOS: R09 passes, composing an accent **fails** | as B |
| Names and states for a screen reader | pass on both (R11) | pass on Android. macOS **fails**: no name for the field, no focus for buttons | as B |
| A phone, and people with a screen reader | untested | untested | untested |
| No less isolation than record 5 | pass on both (R12) | **fails** on both, needs a decision | **fails** on both, needs a decision |
| Builds from its lockfiles, and a Django developer needs no build | pass | pass | pass, also on a machine without Rust |
| The offline command | pass, 13 of 13, and on both apps | the same | pass, 13 of 13, and on both apps |

## Scores

0 to 5, where 3 meets the target. **There's no total**, because the evidence isn't complete for anybody, and a total of the rest would mislead.

| Criterion, weight | A | B | C | Evidence |
|---|---|---|---|---|
| Thin client and changing forms, 25 | 4 | 4 | 4 | R08 is the same for all |
| Persistence and offline, 20 | 3 | 3 | 4 | R02 to R07, the harness, and R04-long |
| Maintenance and builds, 20 | 2 | 2 | 4 | Build time, code, and NSH's releases |
| Interaction and accessibility, 15 | 4 | 2 | 2 | R09 to R11, and Flutter's defects on desktops. Nobody listened yet |
| Integrations and distribution, 10 | – | – | – | Only read about |
| Speed and size, 10 | 4 | 3 | 3 | Memory and saving. No phone |

## Conclusions

**The renderer: A against B.** Flutter offers ready packages for sign-in and secrets, much shorter clean builds and a steady release. It costs the
isolation, about twice the memory on Android, twice the code for the same screen, and correct names on desktops, where NSH did better. Of B's cost, the
bridge is separate: 327 lines by hand, 4,119 generated, and a generator, a package and a crate that must have the same version. Its defaults also reorder
saves, so we had to work around them.

**The core: B against C.** We saw no case in which Rust kept a draft that Dart lost, and none the other way round, except R04-long. Which of the two acknowledges a save sooner differs by machine, by
milliseconds that nobody sees. Neither lost an edit. Rust has one real user, the example app. A gateway or a client without a screen that would share it
is an idea, not a user. That doesn't pay for a second language, the bridge and the longer builds.

**Overall: A, provisional.** The gates decide it. B and C lose the isolation, and on macOS they fail the gate for accessibility. Without those two we'd prefer C, because
it has the least to maintain. A also keeps the way out open: B is the proof that Flutter can take over the same core, so a growing Rust core isn't lost if NSH disappoints.

**The strongest objection:** we'd build on a toolkit that is ten weeks old, had eleven minor versions since, promises nothing for its Rust interface, and has neither a store
for secrets nor a sign-in that fits our version. One maintainer may end up writing for NSH what Flutter has had for years. And the longer we wait, the more it costs to switch to Dart.

**What would reverse it:**

- The maintainer decides that isolation at run time isn't needed, and Flutter's defects on macOS get fixed, or macOS's screen reader is no goal. Then C.
- Storage for secrets or sign-in can't be proven with NSH in about a week. Then choose again, before the client of milestone 1 starts.
- An upgrade of NSH costs more than a few days, or it's given up. Then B if the Rust core has grown, C if it hasn't.

## What each choice costs to carry out

- **A:** nothing to migrate. Fix `DraftStore` for a store that can't be opened at first, fix the example's first read, and take over the loader for forms (549 lines with the
  offline command, written as an experiment).
- **B:** 327 lines of bridge and 742 of screens exist as an experiment. `fieldroom-nsh` (91) and the example's screens go.
- **C:** like B without the bridge. The core's 287 lines in Rust give way to Dart, where 178 lines pass the same contract tests, and still need the kill tests of
  `fieldroom-core`. Dart opened a copy of a store that Rust had written, without a migration, and no user has one. CI, `AGENTS.md`, the design and the roadmap name NSH and Rust in many places. HTTP, the queue and
  signing in don't exist yet, but each one that gets written in Rust adds to this.

**To remove the losers:** nothing outside of `experiments/renderers` and the three workflows `renderers*.yml` refers to them.

- *A stays:* delete `flutter`, `bridge` and `dart_core`. `fieldroom-core` never changed, so its tests don't notice.
- *C wins:* delete `nsh`, `rust`, `bridge` and `flutter/app_b`.
- *Both ways:* keep `fixtures`, `server` and `tests` until something better has their place.

## What we learned about our own app

- **Typing before a late read replaces the older note.** R04 only asks that nothing typed early gets lost. If the first read takes seconds and somebody types
  meanwhile, their text wins for that field, and the stored text is gone with the next save. In all three clients, on purpose, and other fields keep
  their answers. It's rarely seen, because a read takes milliseconds, but the real client should not let anybody type before the draft is there.
- **Milestone 0's screen can lose answers.** Somebody who types before the first read is done saves a draft without the older answers. The three clients here wait. The
  example has to be fixed if A stays.
- **"1,000 characters" has three meanings.** Django and NSH count code points, and so does our limit. Flutter's own counts what looks like one character, so 👩‍🔧 is one instead of
  three, and the server would refuse what the app allowed.
- **"A finger brings the software keyboard"** in [milestone 0's report](0-nsh-feasibility.md) was too much. That emulator shows only the keyboard's toolbar, because it has a hardware keyboard. R10 now takes that away and types on the real one.
- **Workarounds we carry.** Flutter: the group on macOS, the limit, a queue for saves in B. macOS's sandbox is off in Flutter as it is in NSH. NSH: a placeholder as the name of a field on Android,
  and `keyboardShouldPersistTaps`, or the first tap after typing only closes the keyboard.

## What nobody has shown

| Open | Why it matters | Who |
|---|---|---|
| A real phone, arm64 | Speed, its keyboard, background limits. The arm64 packages were built and never started | Someone with a phone |
| VoiceOver and TalkBack, listening | We read what they are given, not what they say | A person |
| The probe for secrets | Only documentation says that the packages work | Next, with NSH |
| Typing Cyrillic or emoji on Android | The test can only type ASCII there | With the phone |
| Dropped frames | See above | With the phone |
| Signed apps | Nothing was signed for distribution or published | Milestone 5 |

## How to run it again

| | |
|---|---|
| The installed apps | [Run 52303136310](https://github.com/vvangelovski/fieldroom/actions/runs/52303136310) at `af04632` for macOS, [run 52296000354](https://github.com/vvangelovski/fieldroom/actions/runs/52296000354) at `9ba7660` for Android, both with the packages built at `9ba7660`. Linux by hand. Every run needs its failures read: a red one is expected, because R04-long and Flutter's R13 fail |
| Build times | [Run 52273478757](https://github.com/vvangelovski/fieldroom/actions/runs/52273478757) at `fe7d8c4` |
| Milestone 0's own checks at `301461d` | [Run 52259666167](https://github.com/vvangelovski/fieldroom/actions/runs/52259666167), and again on Linux by hand |
| Targets | macOS 15 on virtual Apple silicon, Android 14 (API 34, x86-64 emulator, Pixel 6, software graphics), Ubuntu 24.04 with GTK on a virtual display |
| Tools | Rust stable for A and 1.97.0 for B, Flutter 3.50.4, NSH 0.11.1 |

The workflow doesn't run for anybody else's pull request, and CI doesn't need Flutter. By hand:

```sh
cd experiments/renderers
./build.sh c macos my-build
python3 tests/installed.py macos c /Applications/renderer_c.app results
```
