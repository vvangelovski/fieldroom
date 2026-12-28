# 11. Photos are uploaded one by one, and named by their digest

Accepted, 28 December 2026.

## Context

[The design](../fieldroom-design.md) leaves media uploads out of the first release, until a second workflow needs them. The browser app of the inspections
example already takes photos and keeps them, and they had nowhere to go. So this comes earlier.

A command is small and is sent again until there's an answer. A photo has a megabyte or so, often over a bad connection. Together in one request, a
connection that breaks in the last photo would send all of them again. And a command that's refused, because the job was reassigned, shouldn't have cost the
person any of it.

## Decision

- **An action's form can have a `PhotosField`.** Its answer is a list of SHA-256 digests, so a command stays small JSON.
- **The app sends the command first.** If everything else about it is right, the server answers `attachments_missing` and names the digests that it doesn't have. The app
  uploads each with `PUT v1/resources/{key}/attachments/{sha256}`, and sends the same command again.
- **The digest is the name.** Uploading twice changes nothing, a body that was cut off is noticed, and the command's fingerprint covers what's in the photos.
- **An upload belongs to its account and workspace.** Whoever knows a digest can't use another's photo, or find out that it's there.
- **Until the command is accepted, the bytes are in the database,** beside the receipt. The transaction that accepts the command removes them and hands files to the
  project's method, which stores them where it wants. Django's default storage is often a folder that the web server publishes, so nothing is put there by us.
- The first bytes have to be those of a JPEG, PNG or WebP. A photo has 5 MB at most. Nothing is decoded, so there's no dependency on Pillow.

## Consequences

- An app needs no record of what it uploaded. It asks by sending the command. That's one short request more.
- An upload whose command doesn't come is removed after a day, when somebody uploads again. If the command comes later, the app is told what's missing. So an app keeps
  its photos until the receipt.
- All photos of a command are in memory once, when it's accepted: 50 MB with the default `max_count` of 10. A project that needs video or many large files needs another way.
- The first bytes don't show that the rest is a picture. A project that cuts or resizes them has to expect a broken one.
- Files that the project's method stored stay behind if the transaction fails afterwards, as with any upload in Django.
- There's no limit on how much one account may upload within a day.
