# Roadmap

Building a native app for people who work away from a desk should feel like registering a `ModelAdmin`. That decides
what goes in, and in which order.

A milestone is done when its exit test passes on real platforms and [docs/milestones](docs/milestones) says what was
run where. A date isn't part of it. The first release comes after milestone 3: before that, Fieldroom can lose work in
ways we already know about.

## Now: 0, is it feasible?

Rust called from a bundled screen, SQLite, a restart that restores the draft, a clean unsubscribe, keyboard and
labels, on macOS and Android. [What was shown so far](docs/milestones/0-nsh-feasibility.md).

The client is [NSH with the Rust core](docs/adr/0007-keep-nsh-and-the-rust-core.md). The Flutter clients of the study are archived.

## Now too: can the client keep a secret and sign somebody in?

*Exit test: on macOS and Android, an installed app keeps a secret in the system's own store, and signs in through the system's browser.*

[Where that stands](docs/milestones/1-platform-gates.md). The work on the Django side doesn't wait for it. The client's part of milestone 1, which is steps 5 to 7, does.

## 1. Online

*Exit test: a plain Django project serves jobs and validates inspections. The same screens work on both targets.*

In this order, each a pull request or a few:

1. **`django-fieldroom` with a registry.** `Resource`, `Action`, `site.register()`, and system checks that refuse unknown
   fields, required fields we can't draw, and duplicate keys. No HTTP yet.
2. **The protocol as examples.** JSON files for the manifest, a snapshot, a command, each outcome and each error. Python
   and Rust read the same files in their tests. The error codes are fixed here.
3. **Manifest and snapshot endpoints.** Two technicians, one scoped queryset, 250 jobs at most and an error above that.
4. **Commands with receipts.** One transaction: claim the ID, lock the row, check the revision and the permission, validate the
   form, call the service, store the receipt. Tested on PostgreSQL with threads. This is needed online already, because
   a response can get lost there too.
5. **HTTP in the core,** against a scripted server. Decides [the HTTP client](docs/adr/0005-screens-get-no-capabilities.md).
6. **Screens from the manifest.** List, detail, and a form with text, choice, boolean and date.
7. **A prebuilt development app,** so a Django developer needs neither Rust nor an SDK. macOS and an `.apk` first.

Settled before the code: what [a workspace](docs/design-review.md#workspace-isnt-defined) is, and a development token
that can't be mistaken for a real sign-in.

## 2. Offline

*Exit test: submit in airplane mode, kill the app, reconnect, and find exactly one inspection after a response that was
lost on purpose.*

1. **The outgoing queue,** in Rust only. One transaction moves a draft into the queue. The process is killed before and after
   each step that's stored.
2. **Reconnecting,** against a scripted server that drops, delays, repeats and truncates responses, with a clock the
   tests control.
3. **Giving up a command safely,** with [a cancelled receipt](docs/design-review.md#an-uncertain-command-cant-be-given-up-by-asking-for-its-receipt).
4. **The words people see:** draft, saved on device, sending, accepted, needs review, access removed. Tried with somebody who has never
   seen the design.
5. **Airplane mode** on an installed app on both targets.

## 3. Two people at once

*Exit test: two devices submit revision 17 and one succeeds. Reassignment and separate accounts are shown.*

- A helper that advances revisions, and [a test that finds writes that don't](docs/design-review.md#the-revision-only-works-if-every-write-advances-it-and-django-makes-that-easy-to-miss).
- The conflict screen. Somebody who lost access isn't told who has the job now.
- Switching accounts, signing out with unsent work, and removing data after a revocation.
- The Backroom adapter, tested with a private column that must reach neither the API nor SQLite.

**Then 0.1.0,** if the names on PyPI and crates.io are still ours to take.

## 4. A second app

*Exit test: appointments and visit notes for the Salon example, without a change to synchronization.*

This tells whether the core is general or only fits inspections. The Frontroom adapter comes with it.

## 5. Ready for a pilot

*Exit test: a review of data retention, device policy, recovery of migrations, packaging and the support matrix.*

- Sign-in with a real identity provider, on what [the two proofs](docs/milestones/1-platform-gates.md) showed. Signed apps, and the credential store that only those get on macOS.
- An offline access window that a wrong clock can't extend. Backups and encryption on each platform.
- An upgrade of the app with unsent work in the queue, from every released version.
- Measurements on a cheap phone: time to start, to save, to synchronize 250 jobs, and the battery.

## Later, and only with a reason

| What | What it waits for |
|---|---|
| iOS, Windows, Linux as supported targets | Their own run of the installed-app tests, and somebody who needs them. Linux is tested here, but not on a real desktop. |
| Changes instead of whole snapshots | A project with more than 250 jobs per person, and measurements. |
| Wagtail content, Oblik | Milestone 4. |
| `room-core`, a shared Python package | Two projects with the same descriptions, and tests they share. |
| Barcodes, push messages | A second workflow that needs them. |
| Photos in the native app | The server [takes them](docs/adr/0011-photos-go-before-their-command.md). The app needs HTTP in the core first, and the camera or a picker. |

## Each time

- Look at NSH's releases at the start of a milestone, and upgrade in a pull request of its own or write down why not.
- Update the design review when something turns out different.
