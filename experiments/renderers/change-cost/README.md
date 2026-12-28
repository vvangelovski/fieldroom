# What one new kind of control costs

`new-control.patch` adds a `check` field, a box to tick, to the three clients, with a form that has one and a scenario. It isn't applied: it's
here to be counted. On Linux the installed A and C pass its scenario (tick, save, kill, still ticked), and B has the same screen as C.

```sh
git apply experiments/renderers/change-cost/new-control.patch
python3 tests/installed.py linux c <package> results "new control"
```

Compare it with form B, for which nothing of the client changes: one JSON file on the server.
