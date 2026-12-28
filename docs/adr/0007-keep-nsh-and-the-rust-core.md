# 7. Keep NSH and the Rust core, and prove sign-in next

Accepted by the maintainer, 28 December 2026. Records 1 to 5 stay as they are. The architecture is chosen. **The client for milestone 1 isn't
cleared yet**: that takes both proofs below, and [their record](../milestones/1-platform-gates.md) says how far they are.

## What was accepted

- **NSH with the Rust core (A) is the client that we maintain.** `examples/inspections` is where features of the client go. The study's
  app A, in `experiments/renderers/nsh`, stays only as the harness for the scenarios and the measurements, because the
  example doesn't have forms from a server yet. It goes when the example covers what it tests.
- **The two Flutter clients (B and C) are archived, not deleted.** They stay where they are, frozen, and nothing builds them unless somebody asks.
  [How to run them again](../../experiments/renderers/archive/README.md). This replaces "then what lost is deleted" below.
- **The two proofs started on 28 December 2026.** If one is still open around 4 January 2027, that's when we look at this decision again.
  Until both are done, no broad work on the client's features.
- **Rust owns** networking, synchronization, drafts, the queue and reading the protocol. **NSH owns** drawing, input, focus, accessibility and the
  app's lifecycle. What the system offers, such as its browser and its store for secrets, comes through thin adapters.

The rest is the proposal as it was accepted, with its findings and conditions. The study was on virtual Macs, an Android emulator and a virtual Linux
display, and read what screen readers are given. No phone and no listening person was part of it, and that's still so.

## Context

Fieldroom wants to ship one client that a Django developer only points at their project. We built that three times, with
the same form from a server and the same tests: NSH over the core in Rust (A), Flutter over the same core (B), and Flutter
over a core in Dart (C). [The comparison](../milestones/0-renderer-comparison.md) has the results.

All three take a changed form without a build, and have it again offline. They differ in what else they keep, and in what one
maintainer has to carry.

## Decision

Continue with A. Before the first work on the client in milestone 1, prove two things with NSH on macOS and Android: a value in the system's
store for secrets, and a sign-in through the system's browser. If either can't be done in about a week, choose again.

## Why

- **It's the only one whose platform passed every gate we could test.** Its one failure is a defect of our own core. A screen in Flutter reaches the network and the store's file. And on
  macOS, Flutter 3.50.4 doesn't tell a screen reader what a text field is called, what is in it before somebody was there, or which
  button has the focus. We could work around the first two. Composing an accent failed there too.
- **Nothing has to be rewritten,** and it has the least code for a screen.
- **The way out is known.** B shows that Flutter can take over the same core with about 330 lines for the bridge. So the choice of
  the screen's toolkit stays open while the core grows.

## Alternatives

- **C, Flutter with Dart.** The strongest rival. One language, by far the shortest clean builds, a mature toolkit, and packages for secrets and
  sign-in that NSH lacks. Right if the maintainer gives up isolation, and macOS's screen reader isn't needed or Flutter's defects get
  fixed. The cost is a core written again, which grows with each feature that Rust gets.
- **B, Flutter with Rust.** The most to maintain: two languages, a generator, and more generated than handwritten code. It's the way
  out of NSH, not a place to start.
- **Wait.** The Django side of milestone 1 depends on none of this, so it doesn't have to.

## Consequences

- We depend on a toolkit that is ten weeks old and had eleven minor versions in that time. [Record 2](0002-pin-nsh.md) stays important.
- We probably write the store for secrets ourselves, for each platform.
- A clean build takes 11 to 13 minutes on GitHub's machines. A changed screen takes seconds.
- `DraftStore` has to recover when it couldn't be opened at first. The comparison found that it doesn't.
- The experiment stays until the two proofs are done. Then what lost is deleted.

## When to look again

Each of these starts a review of this decision. None of them brings a second client back by itself.

- Signing in or the store for secrets can't be made to work on a platform that we need.
- A person with a screen reader or only a keyboard can't do the work, and we can't fix it from our side.
- A real phone shows a problem that comes back each time: lost input, crashes, speed or battery.
- iOS is wanted, and NSH or our core can't do there what macOS and Android do.
- Keeping up with NSH becomes too much for one maintainer.

The proposal had named these:

- One of the two proofs fails, or an upgrade of NSH costs more than a few days.
- NSH stops being developed.
- The maintainer decides that isolation at run time isn't needed. That's the biggest argument against C.
- Flutter tells macOS about names, texts and the focus.
