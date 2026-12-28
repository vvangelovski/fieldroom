# 7. Keep NSH and the Rust core, and prove sign-in next

Proposed, 28 December 2026. It waits for the maintainer. If it's accepted, records 1 to 5 stay as they are.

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

- One of the two proofs fails, or an upgrade of NSH costs more than a few days.
- NSH stops being developed.
- The maintainer decides that isolation at run time isn't needed. That's the biggest argument against C.
- Flutter tells macOS about names, texts and the focus.
