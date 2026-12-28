# 8. A resource names its model, and its revision isn't one of its fields

Accepted, 28 December 2026.

## Context

In [the design](../fieldroom-design.md) a resource has a key, fields and `get_queryset(request)`. Nothing says which model the fields
belong to until somebody makes a request. The design also lists `id` and `revision` among the fields.

## Decision

- **`model` is required.** The system checks need it to refuse unknown fields.
- **The id and the revision are always sent, and never named in `fields`.** The protocol can't work without them. They'd otherwise be
  there twice, once as data and once as an opaque token, and somebody could leave them out.
- **The revision is a whole number on the model,** called `revision` unless `revision_field` says otherwise. A timestamp can be the same for
  two writes.
- **`fields` are the model's own fields.** No relations, properties or callables until a project needs one.
- **Each app's `fieldroom.py` is imported at the start,** as `admin.py` is. Only an explicit `site.register()` offers something.
- **A key that's used twice fails in `register()`,** not in a system check. The registry would otherwise hold two answers to one question
  until the checks run.
- **A form field with a widget of the project's own counts as unsupported,** even if Django would take plain text for it. An app would show a
  text box where a signature or a map belongs. So does a password, because drafts are stored on the device.
- **Forms are plain ones.** A `ModelForm` checks its answers against a new record, not the one that's changed.

## Consequences

- The example in the design needs `model = WorkOrder`, and shorter `fields`.
- A name from a related record, such as the customer's, can't be sent yet. That's likely the first thing a real project misses.
- Whole numbers of 64 bits are refused, because screens in JavaScript would round them. An id isn't affected, since it's sent as text.
