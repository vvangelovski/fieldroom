# Forms for the experiment

A contract between the three clients and their tests. It isn't Fieldroom's protocol.

- `A.json` to `F.json`: the forms of the brief. `definitions.json` says what a client has to make of each, and lists what isn't a form.
- A form has at most 65,536 bytes, 50 fields and 50 options for a choice. `max_length` counts Unicode code points, as Django does.
- `revision` names one text of the form. `operation_version` changes when answers mean something else. A draft keeps both, and its answers
  by the fields' keys.
- `drafts.json`: answers that both stores have to give back as they got them.
- `offline.json`: the steps and the expected outcome of the offline command.
- `rust-drafts.sqlite3`: a store that the unchanged `fieldroom-core` wrote at 301461d, with invented answers. The test of C opens a copy.

A client keeps the last form it could use for each operation version in `experiment/forms.json` of its data folder. It replaces that file
only with a form that passed every check.
