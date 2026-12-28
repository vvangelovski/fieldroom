# NSH as a web app, offline

A check from 28 December 2026: can the inspections example be a web app, made with NSH 0.11.1, that works for a few hours without a
connection? **In Chromium and WebKitGTK yes, with a store that isn't the Rust core, and for Chromium a changed line in NSH's published
script.** Safari, a tablet and a phone weren't tried. It's an experiment. No decision was made from it yet, and [record 7](../../docs/adr/0007-keep-nsh-and-the-rust-core.md) stands.

## What was found

| Question | Answer |
|---|---|
| Does `examples/inspections` build for the web as it is? | No. SQLite for WebAssembly has undefined symbols when NSH links it. Fixing that wouldn't be enough: the store runs on a thread of its own, which a page doesn't have, and [that SQLite](https://github.com/Spxg/sqlite-wasm-rs) only keeps data in memory by default |
| Do the screens carry over? | The form and the controls do, without a change. [`store.ts`](app/src/store.ts) stands where the crate `fieldroom-nsh` is |
| Does it start without a connection? | Not by itself. NSH makes no service worker, and runs the app in a hidden `about:blank` frame that Chromium doesn't let one serve. [`add_offline.py`](add_offline.py) adds the worker and gives the frame an address. WebKitGTK 2.52.6 also starts without that change |
| Does it keep work, and send it once? | Yes, in IndexedDB. [`check.mjs`](check.mjs) has what was shown in Chromium, and [`check_webkit.py`](check_webkit.py) in WebKitGTK. There, 10 of 10 drafts were still there when the browser was killed right after "Saved on device" |
| Is it ready for offline as soon as it's open? | Not at once. WebKitGTK that was killed as soon as it called the service worker ready had forgotten it in 4 of 6 tries, and in none of 12 when it had a second or more. The app doesn't say yet when it's ready |
| How long is a build? | Under a second for the package, with NSH's web runtime installed |
| How large is it? | About 1.4 MB to download, compressed. 6.5 MB are kept on the device |

[`host.js`](app/host.js) has the store and the sync. It's plain JavaScript that knows nothing about NSH, so a web app without NSH could use it too.

## What wasn't checked

- Safari, an iPhone or iPad, Android's Chrome on a phone, and Firefox. WebKitGTK shares Safari's engine, but isn't Safari.
  [Steps for an iPad](ipad.md) are ready.
- Hours. In WebKitGTK the app was open for 8 minutes without a server, and then started again with a clock 8 hours ahead. A browser may
  also delete a site's data by its own rules, and [WebKit's](https://webkit.org/blog/14403/updates-to-storage-policy/) are kinder to an app on the Home Screen.
- Photos on a slow connection. They're sent, and [as the protocol says](../../protocol/README.md#photos), but only a broken connection was tried.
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

`check_webkit.py` says at its top what it needs. `serve.sh` is for trying it by hand.
