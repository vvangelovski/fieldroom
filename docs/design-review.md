# Design review

A critical reading of [the design, v0.3](fieldroom-design.md) against the source of what it builds on, on 28 December
2026: [NSH v0.11.1](https://github.com/longbridge/nsh/tree/v0.11.1),
[Backroom d3ed156](https://github.com/vvangelovski/django-backroom/tree/d3ed156d9c95fdd6a5ee41b6e44ba0b714769ec7) and
[Frontroom 28d5708](https://github.com/vvangelovski/frontroom/tree/28d5708aaf5058429f33d62d34a5eac2d8c57f95).

**The architecture holds.** The split into a Django package, a Rust core, a thin NSH crate and bundled screens fits
what NSH offers. The offline rules (immutable commands, receipts, snapshots before deltas) are the right ones. What
follows is where the design is wrong, silent or optimistic, with the most expensive first. "Checked" means that we read the code or
ran it. "Open" means that nobody has.

## What has to change

### An uncertain command can't be given up by asking for its receipt

*Before milestone 2.* After a lost response the design looks up `GET commands/{id}`. "Not found" only says that the
server hasn't handled the command **yet**. The request can still be on its way, for example held by a proxy. If the
person discards it or changes the answers, both versions can be accepted.

**Proposal:** retrying with the same ID stays safe. Discarding must be a request as well: the server stores a "cancelled" receipt
under that ID, which makes a late arrival of the command fail. Only then does the device let go.

### The revision only works if every write advances it, and Django makes that easy to miss

*Before milestone 2.* The design asks for this and is right to. But `queryset.update()`, `bulk_update()`, raw SQL and
the admin's editable lists each go around a service. Backroom doesn't help here: it compares digests of the fields in
the form, has no revision, and its documentation says that nothing is locked between the check and the save. Its
actions run in a transaction and don't lock rows either.

**Proposal:** Fieldroom can't guarantee this for a project, so it should help to find what's missing. A helper that
locks a row and advances its revision, and a test utility that runs a project's write paths and fails if a declared field changed and the revision didn't.

### "Workspace" isn't defined

*Before milestone 1.* Receipts are unique per workspace, actor and command, and the device has a store per server, workspace and account. Plain
Django has no workspaces.

**Proposal:** a site-wide method `get_workspace(request)` that returns a string, and by default always the same one.
It has to be there from the start, since it's part of a unique key and of file names on devices.

### Sign-in

*Before a pilot.* The design wants the browser, PKCE and the platform's credential store, from "established libraries".

- Checked: NSH 0.11.1 has no credential store.
- Checked: `nsh-oauth2` 0.3.0, a separate module, has sessions, but needs nsh-core 0.9.
- Since then, [an experiment](milestones/1-platform-gates.md) tries both with NSH 0.11.1.
- Django has no OAuth server, and Fieldroom may not require one.

**Proposal:** the server side takes whatever authentication the project names. Milestone 1 uses a development token against
synthetic data, and says so on the screen. The credential store gets its own decision record, for the keychain and
Android's Keystore, before anybody signs in for real.

### Screens aren't restricted unless the app says so

*Done in milestone 0.* Without `capabilities` in `nsh.json`, screens can call any host and read the store's file on
desktops. See [record 5](adr/0005-screens-get-no-capabilities.md). The catch is that Rust's `nsh_core::fetch` obeys
the same setting, so the core has to bring its own HTTP client.

### `django-fieldroom[backroom,frontroom]` can't be published now

Checked: Frontroom isn't on PyPI, and requires Wagtail 8.1, Django 5.2 and Python 3.12. The name
`django-fieldroom` is free there, as are `fieldroom` and `fieldroom-core` on crates.io. See
[record 6](adr/0006-server-package-boundaries.md).

## What the design leaves open

| Subject | What we found | When |
|---|---|---|
| **No client code** | An app with our crate needs a Rust toolchain to build, and an SDK or a Mac. A Django developer who only registers a resource needs an app that's already built and is told its server. On phones that means a development build we sign and publish. The design promises this without a milestone. | Milestone 1 |
| **Order of saves** | A save per key press on a pool of threads can store the older text last. One thread owns the store ([record 3](adr/0003-one-thread-owns-the-store.md)). | Done |
| **Subscriptions** | NSH has two mechanisms, and only one lets go at a predictable moment ([record 4](adr/0004-subscriptions-are-callbacks.md)). | Done |
| **Backups** | Android backs up an app's data by default. Our example turns it off. On macOS, Time Machine copies the store, and we haven't looked at how to exclude it. | Milestone 5 |
| **Encryption on the device** | SQLite as we build it doesn't encrypt. Phones encrypt their storage, a Mac only with FileVault. Encrypting ourselves needs the credential store first. | Milestone 5 |
| **Being killed in the background** | NSH's documentation says that the system may suspend an app before its background effect runs. So nothing may wait for that moment. Drafts are saved as they change. | Done for drafts |
| **Who may see a draft** | On a shared device, the next account must not see it. The store per account in the design solves that. Milestone 0 has one store and no accounts. | Milestone 1 |
| **Files, not only rows** | The store's folder is one per account, but nothing deletes it after a revocation while the app is closed. That can only happen at the next start, before anything is shown. | Milestone 3 |
| **Clocks** | The offline access window depends on the device's clock, which its owner can set back. Keep the latest time ever seen, and treat a jump backwards as expired. | Milestone 5 |
| **PostgreSQL in tests** | SQLite ignores `select_for_update()`. Tests of concurrency that run on it pass without proving anything. | Milestone 1 |
| **Backroom Extras** | We found no package of that name, and no mention of it in either repository. | Not planned |

## Risks of NSH

NSH does what milestone 0 needs. The risk is its pace: [record 2](adr/0002-pin-nsh.md) has the numbers. What limits
the damage is that the core doesn't know NSH, so the part that must be correct would survive a change of toolkit.
The screens and a bridge of about 150 lines would not.

Another limit is testing. NSH's plain `nsh test` gives an app no data folder, so an app that stores anything can't be
tested that way. We run the same tests with `--target`, on the real platform's controls. And labels that looked right in its
accessibility tree were missing for screen readers on [two of three platforms](milestones/0-nsh-feasibility.md#what-we-learned).

## The design's three questions

| Question | Today |
|---|---|
| Can an ordinary Django developer add a workflow without Rust? | Not yet. It depends on an app that's already built. |
| Can a Rust developer replace a screen without rewriting sync? | For drafts, yes: screens only use three functions. Sync doesn't exist yet. |
| Can a technician tell whether a submission reached the server? | Not yet. Milestone 0 only tells drafts from "Saved on device". |

## Suggested changes to the order

- Move the prebuilt development app into milestone 1. It's what makes the promise to Django developers true, and
  signing takes time to arrange.
- Split milestone 2: first the outgoing queue against a scripted server in Rust, then airplane mode on devices. The
  first part finds most mistakes, and much faster.
- Keep the Salon example (milestone 4) before more adapters. It's the test of whether the core is general.
