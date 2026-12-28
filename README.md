# Fieldroom

Native desktop and mobile apps for Django, for people who work where there's no connection.

A technician opens today's work orders in a basement, records an inspection, closes the app, and reconnects upstairs.
The dispatcher sees the result in Django. If the job was given to somebody else meanwhile, the server keeps that, and the
technician is told.

**That's the goal, not what's here.** Fieldroom is at milestone 0, a test of whether the architecture can work. The Django package
serves records and takes answers, but no app talks to it yet, and nothing is published. Don't use it with real data.

The client is chosen: [NSH with a core in Rust](docs/adr/0007-keep-nsh-and-the-rust-core.md), after [a comparison with two in Flutter](docs/milestones/0-renderer-comparison.md).
It keeps secrets and signs people in on macOS. On Android's emulator signing in [isn't reliable in our test yet](docs/milestones/1-platform-gates.md), and no phone was tried. Before that's settled, the client gets no new features.

## What's here

- `fieldroom-core`, in Rust, keeps drafts in SQLite and tells screens when they change.
- `fieldroom-nsh` offers that to screens written in TSX for [Native Shell](https://github.com/longbridge/nsh).
- An [example app](examples/inspections) with one form. Its draft is still there after the app is killed.
- [`django-fieldroom`](django-fieldroom), where a Django project declares what an app may show, and an [example project](examples/inspections-server).
- [The protocol](protocol/README.md) between the two, as examples. No app speaks it yet.
- [What was tested, and on what](docs/milestones/0-nsh-feasibility.md).

## Read more

- [The design](docs/fieldroom-design.md), and [our review of it](docs/design-review.md) against what NSH, Backroom and Frontroom can do
- [Roadmap](ROADMAP.md)
- [Decisions](docs/adr/README.md)
- [Working on Fieldroom](AGENTS.md), with the rules
- [Building and testing on your machine](docs/local-verification.md)

## Licence

[MIT](LICENSE)
