# Results behind the renderer comparison

[The report](../0-renderer-comparison.md) reads them. `installed.py` and `build_times.py` in `experiments/renderers/tests` wrote them.

- `raw/`: the runs in the report. `…-measured.json` has every sample, `…-keyboard.json` is R10.
- `first-rounds/`: the ones before, numbered, with their failures. Most failures there are the test driver's.
- `build-times-*.json`: seconds, each build on its own.
