# NSH as a web app, offline

A check from 28 December 2026: can the inspections example be a web app, made with NSH 0.11.1, that works for a few hours without a
connection? **In Chromium yes, with a changed line in NSH's published script and a store that isn't the Rust core.** Safari and a phone
weren't tried. It's an experiment. No decision was made from it yet, and [record 7](../../docs/adr/0007-keep-nsh-and-the-rust-core.md) stands.

## What was found

| Question | Answer |
|---|---|
| Does `examples/inspections` build for the web as it is? | No. SQLite for WebAssembly has undefined symbols when NSH links it. Fixing that wouldn't be enough: the store runs on a thread of its own, which a page doesn't have, and [that SQLite](https://github.com/Spxg/sqlite-wasm-rs) only keeps data in memory by default |
| Do the screens carry over? | The form and the controls do, without a change. [`store.ts`](app/src/store.ts) stands where the crate `fieldroom-nsh` is |
| Does it start without a connection? | Not by itself. NSH makes no service worker, and runs the app in a hidden `about:blank` frame that Chromium doesn't let one serve. [`add_offline.py`](add_offline.py) adds the worker and gives the frame an address |
| Does it keep work, and send it once? | Yes, in IndexedDB. [`check.mjs`](check.mjs) has what was shown |
| How long is a build? | Under a second for the package, with NSH's web runtime installed |
| How large is it? | About 1.4 MB to download, compressed. 6.5 MB are kept on the device |

[`host.js`](app/host.js) has the store and the sync. It's plain JavaScript that knows nothing about NSH, so a web app without NSH could use it too.

## What wasn't checked

- Safari, an iPhone or iPad, Android's Chrome on a phone, and Firefox.
- Hours. The server was gone for seconds. Nothing in the app counts time, but a browser may delete a site's data by its own rules.
- Sending photos. The [protocol](../../protocol/README.md) has none yet, so they stay on the device, and the app says so.
- Signing in. It uses the example's development token, and one account.
- An update of the app while work waits, two open tabs, and a full disk.

## Run it

It needs the pinned `nsh`, Node with Playwright and its Chromium, and a Python with `django-fieldroom`.

```sh
uv venv .local/web && uv pip install --python .local/web -e django-fieldroom
nsh package experiments/web/app --target web -o .local/site
python3 experiments/web/add_offline.py ".local/site/Fieldroom Web Check"
node experiments/web/check.mjs ".local/site/Fieldroom Web Check" .local/web/bin/python
```
