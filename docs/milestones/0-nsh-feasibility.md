# Milestone 0: is it feasible?

**Yes, with the limits below.** The exit test passes on macOS 15 and in an emulator of Android 14, on machines of GitHub, with NSH 0.11.1.
Nobody has used the app on a real phone, or with VoiceOver or TalkBack switched on.

The exit test, from [the design](../fieldroom-design.md#8-delivery-plan): *Build and install on macOS and Android. Call Rust from a bundled screen,
write SQLite, restart, restore state and unsubscribe cleanly. Test keyboard, focus and screen reader labels.*

## What was shown

Each pull request runs all of this again, in [CI](../../.github/workflows/ci.yml). It keeps the pictures.

| | macOS 15, Apple silicon | Android 14, x86-64 emulator | Linux, GTK on a virtual display |
|---|---|---|---|
| The app is packaged and installed | Yes, unsigned | Yes, with a debug key | Yes, from its folder |
| A bundled screen calls Rust, which writes SQLite | Yes | Yes | Yes |
| `SIGKILL`, a new process, the same draft | Yes | Yes, with `am force-stop` | Yes |
| A closed screen leaves no observer | Yes | Yes | Yes |
| The form can be filled in with only a keyboard | Yes | Yes | Yes |
| Each control has a role and a name for a screen reader | Yes | Yes, after a workaround | Yes, after a fix |
| A finger brings the software keyboard | – | Yes | – |
| Screens reach neither the network nor the store's file | Yes | Yes | Yes |

The first seven rows come from the installed-app tests, `examples/inspections/tests/installed_*`. They read the app through the platform's
accessibility API and send it keys. The last row comes from the screen tests, which run on each platform too. The core's own
tests also kill a process in the middle of saving.

The `arm64` package for phones is built, but was never started.

## What we learned

- **Labels need a look at each platform.** The same code gave three different results. On Linux, a status told a screen
  reader that it was there, but not what it said. On Android, NSH puts an input's label on a view around it, so the field
  itself has no name. We use a placeholder there. NSH's own headless accessibility tree showed neither problem.
- **Capabilities have to be declared,** and an empty declaration refuses the window as well. See
  [record 5](../adr/0005-screens-get-no-capabilities.md).
- **NSH's plain `nsh test` has no data folder,** so we always test on a platform.
- **Choices are one stop of the Tab key,** and the arrows go through them, on all three.
- **The first build is slow.** On GitHub's machines NSH and our crate took about 15 minutes per platform, and with a cache
  a few. A Django developer shouldn't have to do that at all, which the [roadmap](../../ROADMAP.md) deals with.

## What wasn't shown

| Not tested | Why it matters | When |
|---|---|---|
| A real phone | Its keyboard, its speed, and what its maker changed about background apps | Before milestone 1 is done |
| VoiceOver and TalkBack themselves | We read what they are given. How it sounds, and in which order, takes a person | Before milestone 1 is done |
| A power cut | Only SQLite's documentation says that a commit survives it | Not planned |
| A signed app, or one from a store | macOS refuses an unsigned download | Milestone 5 |
| How long a save takes on a slow phone | Each key press is one | Milestone 1 |
| iOS and Windows | They aren't among the first targets | No plan |
