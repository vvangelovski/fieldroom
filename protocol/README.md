# The protocol, version 1

What a server with `django-fieldroom` and a native app say to each other. The files in [`v1`](v1) are part of it: the server's tests
read them, and so must the tests of whatever client is chosen. The Rust core has fixture tests and no command transport yet.

It isn't frozen. That happens with the first release.

## Requests

All below the address where a project puts Fieldroom, such as `/fieldroom/`.

| Request | Answer |
|---|---|
| `GET v1/manifest` | [`manifest.json`](v1/manifest.json): who's signed in, the resources, and the actions with their forms |
| `GET v1/resources/{key}` | [`snapshot.json`](v1/snapshot.json): every record this account may see, or an error if there are too many. Never a part of them. |
| `POST v1/resources/{key}/{id}/actions/{action}` | A command and its receipt, [`command.json`](v1/command.json) |
| `PUT v1/resources/{key}/attachments/{sha256}` | Takes the bytes of one photo, see [Photos](#photos) |
| `GET v1/commands/{command_id}` | Authorized receipt lookup with the original `Fieldroom-Intent` header |

## Rules

- **An app ignores what it doesn't know, the server refuses it.** A newer server may add members to an answer. A member that a server drops
  in silence could have been one that mattered.
- **An id, a revision and a manifest's revision are opaque text.** Compare them for equality and nothing else.
- Each snapshot record carries an immutable `incarnation` in lowercase hyphenated UUID form.
  Save it alongside the original id, revision and answers. Include it verbatim in every command
  and retry, including after an upload. Missing or malformed identity gives `malformed_request`.
  Never derive it from a later snapshot. Changing it under a successful command id gives
  `command_id_reused`. [Legacy recovery](../django-fieldroom/README.md#incarnation-rollout-and-recovery).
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
| `photos` | Only in forms. A list of digests, `max_count` at most and none of them twice. See [Photos](#photos) |
| `datetime`, `integer` | Only in records. An integer has 32 bits |

`null` means that there's no value. In a form that's the same as leaving the answer out.

**An action with a `required` field of a kind that the app doesn't know can't be used in it.** The app says that it needs an update. An optional one is
left out, and so is its answer.

## Commands

- Save the original manifest workspace and `account.id` as `workspace` and `account_id`
  with the snapshot. Generate a lowercase command UUID once. Keep the target and
  entire body unchanged through staging, restart and retry.
- Compute `intent` as lowercase SHA-256 hex of the UTF-8 JSON array
  `["fieldroom.v1", resource_key, record_id, action_key, command]`. Use string keys
  and a string id. Include every command member. Sort object keys recursively by
  Unicode code point, preserve array order and omit whitespace. Use literal Unicode
  and JSON string escaping as in Python `json.dumps(value, ensure_ascii=False,
  sort_keys=True, separators=(",", ":"))`. Only integer JSON numbers are allowed.
  Stay within safe integers in browsers. The [example](v1/command.json) uses
  `jobs`, `17`, `inspect`.
- Require matching command id, intent and accepted outcome before clearing work.
  Send the original digest in `Fieldroom-Intent` on GET. An authorized identical
  retry returns the original receipt. Its revision describes the past operation
  and is null after deletion. Refresh the snapshot for current state.
- A lookup returning `not_found` is inconclusive. The write could still be in
  flight, inaccessible, ambiguous or for a retired identity. Preserve the queue.
- A command that was refused has no receipt. Only what was done has one.
- The `Content-Type` is `application/json`.
- `action_version` is the version of the form that the person filled in, also if there's a newer one by now.

## Photos

[`photos.json`](v1/photos.json) has the whole exchange, with a very small photo.

1. The app makes the photo ready and stores it. Its name is the SHA-256 digest of exactly these bytes, as 64 lowercase hexadecimal digits.
2. It sends the command with the digests as the answer, **without uploading first**. If the command would be refused anyway, nobody waits for an upload.
3. If all the rest is right, the answer is `attachments_missing`, with the digests that the server doesn't have in `missing`.
4. The app sends a `PUT` for each of these, with the bytes as the body. Any of them can be repeated.
5. It sends the same command again, with the same id.

- **An app keeps its photos until it has the receipt.** The server only keeps an upload for a day, and may ask again.
- JPEG, PNG and WebP, up to 5 MB (5,242,880 bytes) each. The server goes by the bytes and not by the `Content-Type`. A longer side of 2,048 pixels is plenty.
- If the same photos are missing right after they were uploaded, the app stops for now and tries again later, as after a lost connection.

## Errors

[`errors.json`](v1/errors.json) has each code with its status. The `message` is for developers and logs. Only the messages in `fields` and `form` are for people,
in the language that the project chose for the request.

| Code | What the app does with a command |
|---|---|
| `malformed_request`, `request_too_large`, `command_id_reused` | Stops it and reports a fault in the app. Sending it again can't help. |
| `not_signed_in` | Pauses the account and asks to sign in |
| `not_allowed`, `not_found` | Stops it, refreshes, and removes what's no longer visible. The server doesn't say if the record exists. |
| `stale_incarnation` | Stops and retains the original work for review. Never rebase onto a replacement. |
| `stale_revision` | Refreshes and asks the person to look again |
| `unsupported_action_version` | Keeps the answers, fetches the manifest, and asks the person to go through the new form |
| `attachments_missing` | Uploads what's in `missing`, and sends the same command again |
| `unsupported_photo` | Only for uploads: says which photo can't be sent, and reopens the draft |
| `invalid_answers` | Shows the messages and reopens the draft. The corrected one gets a new id. |
| `too_many_records` | Only for snapshots, with more than `limit` different records: says so, and keeps showing the last complete one with its time |

There may be more codes later. For one it doesn't know, and for an answer without a code, an app goes by the status:

- 429, 5xx, a timeout or a lost connection: it's **uncertain** if the command was done. Try the same one later.
- Any other: stop and show it.
