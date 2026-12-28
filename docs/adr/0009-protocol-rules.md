# 9. The server refuses what it doesn't know, and an app ignores it

Accepted, 28 December 2026.

## Context

[The design](../fieldroom-design.md#5-wire-contract) sketches the endpoints, the command and the outcomes. Commands wait on devices
for days, so an app and a server of different ages will meet. [The protocol](../../protocol/README.md) has all the details. These are
the choices that would be costly to change later.

## Decision

- **Resources get a path of their own,** `v1/resources/jobs`, where the design has `v1/jobs`. Otherwise a project's key could be one of our names,
  such as `manifest`, and each endpoint we add later could break a project.
- **A record's id, revision and permitted actions are beside its values,** not among them, so a field can have any name.
- **An app ignores unknown members, the server refuses them.** The design allows additive optional fields. That works for answers.
  In a command, dropping one in silence could change what the person meant.
- **An app goes by the code of an error, and by its status only for codes it doesn't know.** Three different things are a 409.
- **There's no list of required client features.** An app sees from the kinds of the fields if it can draw a form.
- **Answers to a form that changed are never dropped.** An answer that the form doesn't have is an error in that field, and an older
  `action_version` is an error of its own. In both the person keeps what was entered.

## Consequences

- A new optional member in a command needs a server that already knows it, so the app has to look at the manifest first.
- Whoever removes a form's field without raising the version sends people back to their drafts. That's better than losing the answer.
