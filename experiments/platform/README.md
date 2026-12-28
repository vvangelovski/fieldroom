# Two proofs: a secret, and signing in

[Record 7](../../docs/adr/0007-keep-nsh-and-the-rust-core.md) wants two things shown before the client grows. **What passed, and where, is in
[the gates' record](../../docs/milestones/1-platform-gates.md).** This is the experiment. Nothing outside this folder needs it, and it isn't Fieldroom's sign-in.

| Path | What |
|---|---|
| `session` | The rules, in Rust without NSH: OAuth with PKCE, and what's kept where. `cargo test` runs them against the service below |
| `ext/gates-nsh` | What the screen gets: who is signed in, and a few buttons. No token, code or address |
| `ext/nsh-oauth2` | [A copy](ext/nsh-oauth2/CHANGES.md) of the library that opens the browser and waits for its answer |
| `App.tsx` | One screen, with the example's controls |
| `identity` | A real OAuth server, django-oauth-toolkit, for two made-up people. It runs on this machine only, and forgets everything |
| `tests/installed.py` | Uses the installed app with the system's browser, and kills it |
| `tests/by_hand.py` | Leads a person through the same on their own Mac |

## Run it

The app has an id of its own, `org.fieldroom.gates`, which is also the name of its entries in the system's store.

```sh
python3 -m venv .venv && .venv/bin/pip install -r identity/requirements.txt     # Python 3.10 or newer
(cd session && cargo test)
(cd session && cargo test --features system-store --test store)    # writes test entries to your keychain, and removes them

nsh package . --target macos                                       # it says where the app is. Copy it to /Applications
python3 tests/installed.py macos "/Applications/Fieldroom Gates.app" results
nsh package . --target android --abi x86_64                        # arm64-v8a on Apple silicon
python3 tests/installed.py android <the .apk> results
```

- **On your own Mac** it uses your default browser and your login keychain, and removes its entries at the end. It doesn't lock
  the keychain or write a broken entry to it, so `locked` and `damaged` say `untested`. The terminal needs Accessibility. Don't touch the Mac meanwhile.
- **Android** has to be an emulator without Google Play. Chrome's data on it is erased.
- **Linux** works for developing, with a script instead of a browser. It's evidence for neither proof.

`.venv/bin/python tests/by_hand.py <the .app>` leads a person through it on their own Mac, in any browser, and removes what it stored. Otherwise, by hand, start `.venv/bin/python identity/service.py 8766` and the app. On an emulator or a phone, also `adb reverse tcp:8766 tcp:8766`.
