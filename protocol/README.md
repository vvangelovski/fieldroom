# The protocol, version 1

What a server with `django-fieldroom` and a native app say to each other. The files in [`v1`](v1) are part of it: the server's tests
read them, and so must the tests of whatever client is chosen. **None is chosen yet, so today only Python reads them.**

It isn't frozen. That happens with the first release.

## Requests

All below the address where a project puts Fieldroom, such as `/fieldroom/`.

| Request | Answer |
|---|---|
| `GET v1/manifest` | [`manifest.json`](v1/manifest.json): who's signed in, the resources, and the actions with their forms |
| `GET v1/resources/{key}` | [`snapshot.json`](v1/snapshot.json): every record this account may see, or an error if there are too many. Never a part of them. |
| `POST v1/resources/{key}/{id}/actions/{action}` | A command and its receipt, [`command.json`](v1/command.json) |
| `GET v1/commands/{command_id}` | The same receipt again, for the account that sent the command |

## Rules

- **An app ignores what it doesn't know, the server refuses it.** A newer server may add members to an answer. A member that a server drops
  in silence could have been one that mattered.
- **An id, a revision and a manifest's revision are opaque text.** Compare them for equality and nothing else.
- Times are UTC and end in `Z`. A `date` is `2026-12-28`, without a time zone.
- An app keeps its data apart by server, workspace and account id. If an answer names another workspace or account than the one it asked for, it
  belongs somewhere else.
- `development: true` means that nobody really signed in. The app has to say so on the screen.

## Fields

| `kind` | In records and answers |
|---|---|
| `text` | Text. In a form, `max_length` counts Unicode code points, and `multiline` asks for a larger box |
| `choice` | The `value` of one of the `options`, or `null`. A record may have an old value that isn't among them |
| `boolean` | `true` or `false`. If it's `required` in a form, only `true` is accepted, as with Django |
| `date` | Text |
| `datetime`, `integer` | Only in records. An integer has 32 bits |

`null` means that there's no value. In a form that's the same as leaving the answer out.

**An action with a `required` field of a kind that the app doesn't know can't be used in it.** The app says that it needs an update. An optional one is
left out, and so is its answer.

## Commands

- The id is a new random UUID, in lowercase. A retry sends the same id with exactly the same content. The server then does it at most once, and
  answers with the receipt of the first time.
- A receipt says that something happened. What the record looks like now is in the next snapshot. `revision` is `null` if the action removed the record.
- `not_found` for a receipt means that the command wasn't handled **yet**. It may still be on its way, so it isn't safe to give it up.
  [That needs a request of its own](../docs/design-review.md#an-uncertain-command-cant-be-given-up-by-asking-for-its-receipt), which comes
  with milestone 2.
- A command that was refused has no receipt. Only what was done has one.
- The `Content-Type` is `application/json`.
- `action_version` is the version of the form that the person filled in, also if there's a newer one by now.

## Errors

[`errors.json`](v1/errors.json) has each code with its status. The `message` is for developers and logs. Only the messages in `fields` and `form` are for people,
in the language that the project chose for the request.

| Code | What the app does with a command |
|---|---|
| `malformed_request`, `request_too_large`, `command_id_reused` | Stops it and reports a fault in the app. Sending it again can't help. |
| `not_signed_in` | Pauses the account and asks to sign in |
| `not_allowed`, `not_found` | Stops it, refreshes, and removes what's no longer visible. The server doesn't say if the record exists. |
| `stale_revision` | Refreshes and asks the person to look again |
| `unsupported_action_version` | Keeps the answers, fetches the manifest, and asks the person to go through the new form |
| `invalid_answers` | Shows the messages and reopens the draft. The corrected one gets a new id. |
| `too_many_records` | Only for snapshots, with more than `limit` different records: says so, and keeps showing the last complete one with its time |

There may be more codes later. For one it doesn't know, and for an answer without a code, an app goes by the status:

- 429, 5xx, a timeout or a lost connection: it's **uncertain** if the command was done. Try the same one later.
- Any other: stop and show it.
