# Can the client keep a secret, and sign somebody in?

The two proofs that [record 7](../adr/0007-keep-nsh-and-the-rust-core.md) asks for before the client gets new features. Started on 28 December 2026.
[The experiment](../../experiments/platform/README.md) has the app, the test identity service and the commands.

| | macOS | Android, emulator | Android, a phone |
|---|---|---|---|
| **A. A secret in the system's store** | Passed | Open | Untested |
| **B. Signing in with the system's browser** | Passed | Open | Untested |

**macOS passed. On Android each scenario passed, but not in every run: the sign-in page sometimes disappears, and we don't know why yet.** An emulator isn't a phone, so nothing here says that one works.

## What was run

The installed app, with real clicks, against a real OAuth server on the same machine, with two made-up people. The test ends the app by killing it.

| | macOS | Android |
|---|---|---|
| Machine | GitHub's virtual Mac, macOS 15.8.3 | An emulator with Android 14, x86-64, on GitHub's Linux |
| Browser | Safari | Chrome 113, in a Custom Tab |
| Store | The login keychain, in one that's thrown away | A file that a key in Android's Keystore encrypts |
| Run | [`b7b40b6`](https://github.com/vvangelovski/fieldroom/actions/runs/52353792130/job/161927986830) | [`b7b40b6`](https://github.com/vvangelovski/fieldroom/actions/runs/52353792130/job/161927986818), where `sign-out` failed |

| Scenario | Proof | macOS | Android |
|---|---|---|---|
| `sign-in`: signs in, is killed, is still signed in, and the service agrees | A, B | pass, also by hand | pass |
| `offline`: a restart without the service still knows who it is, and can sign out | A | pass | pass |
| `sign-out`: the secret is gone here, and ended at the service | A, B | pass, also by hand | pass |
| `accounts`: each has their own secret | A, B | pass | pass |
| `cancel`: giving up or refusing signs nobody in, and the next try works | B | pass, Cancel also by hand | pass |
| `callbacks`: an answer that nobody waits for, a forged one and an old one change nothing | B | pass | pass |
| `locked`: a locked store asks for unlocking, and loses nothing | A | pass | untested, the key doesn't depend on the lock screen |
| `damaged`: it says so, and signing in works again | A | pass, for an entry | pass, for an entry, the whole file, and a file that's gone |
| `no-plaintext`: no token in the app's files, in the log or on the screen | A | pass, the files also by hand | pass |

**By hand**, on 28 December 2026: Vasil Vangelovski did it on their own Mac, an Apple M2 Pro with macOS 26.7.3, with Firefox as the browser and their own login keychain. All six steps
of [`by_hand.py`](../../experiments/platform/tests/by_hand.py) passed at `bd419a7`: signing in, still signed in after the app was killed, using the stored secret, signing out, giving
up, and no token in the app's files. The person said what the app showed. The script checked the keychain and the service.

The app asks for a code with PKCE (S256), has no client secret, and never shows a page for a password itself. Its screen gets who is signed in, and no token, code
or address. If the store can't be used, nobody is signed in and nothing is written elsewhere.

## What it found

- **On Android, a damaged file kept everybody out for good.** The library then refuses to open, to create and to delete its store. The first run in the emulator
  showed it. The app now removes the file and its key itself (`ext/gates-nsh/src/wipe.rs`). Fieldroom's own client needs the same.
- **On macOS an entry belongs to the app's signature.** An app that's only signed ad hoc has another one after each build, and then macOS refuses it the entry until the
  person allows it. We saw that with an entry that the test wrote, and haven't tried a real update. A release needs a stable signature.
- The names of the entries are readable in Android's file, and they have the account's id in them. The tokens aren't.
- No release of `nsh-oauth2` fits our NSH yet, so [a copy](../../experiments/platform/ext/nsh-oauth2/CHANGES.md) is in the experiment.
- If the app dies between the service's answer and the write, the replaced token is lost, and that person signs in again.
- If only the list of accounts is damaged, tokens of others may stay in the store without a name. They're still encrypted.

## What isn't shown

- **A phone.** No job has one. It takes a phone with USB debugging, `nsh package . --target android --abi arm64-v8a`, `adb reverse tcp:8766 tcp:8766` and the scenarios
  by hand, among them one with the screen locked and one after a restart of the phone. The package for its processor builds.
- **TLS and a real identity provider.** The service is on `127.0.0.1` without either.
- **A signed Mac app.** The keychain that belongs to an app takes a paid account. This uses the login keychain, which other apps of the same person may ask for.
- **A locked or damaged keychain on somebody's own Mac.** Only GitHub's was treated like that, because it can be thrown away.
