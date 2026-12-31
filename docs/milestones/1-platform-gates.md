# Can the client keep a secret, and sign somebody in?

The two proofs that [record 7](../adr/0007-keep-nsh-and-the-rust-core.md) asks for before the client gets new features. Started on 28 December 2026.
[The experiment](../../experiments/platform/README.md) has the app, the test identity service and the commands.

| | macOS | Android, emulator | Android, a phone |
|---|---|---|---|
| **A. A secret in the system's store** | Passed | Passed | Untested |
| **B. Signing in with the system's browser** | Passed | Open | Untested |

**The secret passed on both. Signing in passed on macOS, and stays open on Android:** each scenario passed there, but in 3 of the first 9 runs at GitHub the sign-in page went away by itself once.
[That reason](#open-the-sign-in-page-on-android) is outside the app. In 5 later runs the test didn't find the page's buttons, though they were on the screen in at least one, and we don't know why. An emulator isn't a phone, so nothing here says that one works.

**Around 4 January 2027 the maintainer looks at [record 7](../adr/0007-keep-nsh-and-the-rust-core.md#what-was-accepted) again,** if a proof is still open then. Signing in on Android is.

## What was run

The installed app, with real clicks, against a real OAuth server on the same machine, with two made-up people. The test ends the app by killing it.

| | macOS | Android |
|---|---|---|
| Machine | GitHub's virtual Mac, macOS 15.8.3 | An emulator with Android 14, x86-64, on GitHub's Linux |
| Browser | Safari | Chrome 113, in a Custom Tab |
| Store | The login keychain, in one that's thrown away | A file that a key in Android's Keystore encrypts |
| Run | [`b7b40b6`](https://github.com/vvangelovski/fieldroom/actions/runs/52353792130/job/161927986830) | [`b7b40b6`, second try](https://github.com/vvangelovski/fieldroom/actions/runs/52353792130/job/161948925895) and [`2390768`](https://github.com/vvangelovski/fieldroom/actions/runs/52368506537/job/161978314113) |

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

## Open: the sign-in page on Android

In 3 of the first 9 runs at GitHub, one sign-in of about ten didn't finish: Chrome was no longer on the screen. In the last of them the app said "Cancelled", which is right when the browser is gone. The
scenarios after it passed.

| Run | Where | What the test saw |
|---|---|---|
| [`2edfa5d`](https://github.com/vvangelovski/fieldroom/actions/runs/52338951559/job/161876985769) | `accounts` | Nothing of Chrome |
| [`0d635e9`](https://github.com/vvangelovski/fieldroom/actions/runs/52347773976/job/161907316105) | `sign-out` | Nothing of Chrome |
| [`b7b40b6`, first try](https://github.com/vvangelovski/fieldroom/actions/runs/52353792130/job/161927986818) | `sign-out` | The app, with "Cancelled" |

- **Not the reason, as far as we know: a crash of Chrome's graphics.** On an emulator on an Apple M2 Pro (Android 14, arm64, the same Chrome) Chrome's process for graphics crashed 2 to 6 times in a scenario. After six
  [Chrome ends itself](https://raw.githubusercontent.com/chromium/chromium/113.0.5672.136/content/browser/gpu/gpu_process_host.cc). 35 of 36 repeats of `sign-out` passed there, and in the other one a tap did nothing. Without Vulkan
  in Chrome there were no crashes, 6 of 6 repeats passed, and then all scenarios. But GitHub's emulator [had none with Vulkan either](https://github.com/vvangelovski/fieldroom/actions/runs/52368506537/job/161978314113).
- **The reason, in the one failure that has a log: Google's Play services restarted.** At [`4cf1fd9`](https://github.com/vvangelovski/fieldroom/actions/runs/52378536292/job/162012885908) `accounts` lost the page the same way. Android's log says
  that Play services ended, and that it then killed Chrome, which "depends on provider com.google.android.gms/.fonts.provider.FontsProvider in dying proc". The app was right to say "Cancelled". The three before
  look the same, but have no log.
- **So it was neither the app nor how the test uses it.** On a phone it can happen too when Play services update themselves. Then the person presses "Sign in" again.
- **Turning Play services off isn't the answer.** In 4 runs without them the page never went away, but the second failure came twice, and Android put a warning over the page. So the test leaves them on.

**A second failure is still unexplained: the test doesn't find the buttons.** The service had answered with 200 and Chrome's tab was open, but for 90 seconds the tree that a screen reader gets had at most the page's heading.
It came in 5 runs, and two of them have a picture of the screen, which don't show the same:

| Run | Vulkan in Chrome | Play services | On the screen |
|---|---|---|---|
| [`e1f64b4`](https://github.com/vvangelovski/fieldroom/actions/runs/52371995021/job/161990399256) | off | on | No picture |
| [`c635736`](https://github.com/vvangelovski/fieldroom/actions/runs/52375363064/job/162001949851) | off | on | No picture |
| [`6f1616c`, second try](https://github.com/vvangelovski/fieldroom/actions/runs/52386694554/job/162049708552) | on | off | No picture |
| [`57996ae`, third try](https://github.com/vvangelovski/fieldroom/actions/runs/52392630819/job/162074068235) | on | off | An empty page |
| [`c9abd40`](https://github.com/vvangelovski/fieldroom/actions/runs/52473404225/job/162330305878) | on | on | The whole page, with both buttons |

- **In the last one a person could have signed in,** and only the tree was incomplete. Somebody with a screen reader may not have found the buttons. In the one with the empty page nobody could.
- The empty page came with Play services off, which the test doesn't do any more. One picture doesn't show that this was the reason.
- Neither Vulkan nor Play services explains the incomplete tree. It came with each of them on and off.

**Next: a phone with a current Chrome.** If signing in works there many times in a row, also with TalkBack, the emulator's Chrome 113 is to blame, and the test needs a newer one. The test prints a picture of the emulator's
screen when a scenario fails.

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
