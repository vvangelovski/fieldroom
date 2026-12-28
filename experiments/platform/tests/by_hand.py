#!/usr/bin/env python3
"""
The two proofs of ADR 7 with a person at their own Mac, in whichever browser they use. About two minutes.

    .venv/bin/python tests/by_hand.py "<somewhere>/Fieldroom Gates.app"

It says what to press. What it can check itself, it checks: what the identity service was asked, and which entries are in
the login keychain. It never reads a secret, and needs neither Accessibility nor /Applications. In the end it removes
the app's entries, its folder and its link scheme from this Mac. What it says goes for this Mac and this browser only.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from installed import APP, Service, run

HOME = Path.home() / "Library/Application Support" / APP
NAMES = ("accounts", "refresh:test-ana", "refresh:test-boris")
LINKS = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"


def entries():
    return [name for name in NAMES if run("security", "find-generic-password", "-s", APP, "-a", name, check=False)]


def processes(app):
    return [int(pid) for pid in run("pgrep", "-f", f"{app}/Contents/MacOS/", check=False).split()]


def kill(app):
    for pid in processes(app):
        os.kill(pid, signal.SIGKILL)
    while processes(app):
        time.sleep(0.1)


def restart(app):
    kill(app)
    run("open", "-n", app)


def until(check, seconds=180):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.5)
    return False


def sees(text):
    return input(f"   Does the app say “{text}”? [y/n] ").strip().lower().startswith("y")


def main(app):
    app = Path(app).resolve()
    if HOME.exists() or entries() or processes(app):
        raise SystemExit(f"Something of {APP} is here already: a process, {HOME} or keychain entries {entries()}. Look at it first.")
    service, said = Service(), {}

    def step(name, passed):
        said[name] = "pass" if passed else "fail"
        print(f"   {said[name]}: {name}\n", flush=True)

    try:
        run(LINKS, "-f", app)
        restart(app)
        print("1. In the app, press “Sign in”. In the browser choose “I am Ana Test”, then “Allow Fieldroom”.\n"
              "   If the browser asks whether it may open Fieldroom Gates, allow it. I wait three minutes.", flush=True)
        came = until(lambda: 200 in service.asked("authorization_code") and "refresh:test-ana" in entries())
        step("signs in with the browser", came and sees("Signed in as Ana Test, confirmed"))

        print("2. I end the app without asking it, and start it again.", flush=True)
        restart(app)
        step("still signed in after the app was killed", sees("Signed in as Ana Test, not checked yet"))

        print("3. Press “Check with the service”.", flush=True)
        step("the stored secret still works", until(lambda: 200 in service.asked("refresh_token")) and sees("Signed in as Ana Test, confirmed"))

        print("4. Press “Sign out”.", flush=True)
        gone = until(lambda: not entries() and service.asked("/o/revoke_token/"))
        restart(app)
        step("signing out removes the secret, also after a restart", gone and sees("Signed out"))

        print("5. Press “Sign in” again. This time go back to the app and press “Cancel”.", flush=True)
        step("giving up signs nobody in", sees("Cancelled") and not entries())

        tokens = service.issued()
        files = b"".join(file.read_bytes() for file in HOME.rglob("*") if file.is_file())
        step("no token in the app's files", bool(tokens) and not any(token.encode() in files for token in tokens))
    finally:
        kill(app)
        for name in entries():
            run("security", "delete-generic-password", "-s", APP, "-a", name)
        shutil.rmtree(HOME, ignore_errors=True)
        run(LINKS, "-u", app, check=False)
        service.end()
        system = subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True, check=False).stdout.strip()  # noqa: S607
        print(json.dumps({"macOS": system, "steps": said}, indent=1))
        print(f"Removed the app's data. Left in the keychain: {entries() or 'nothing of it'}.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.platform != "darwin":
        raise SystemExit(__doc__)
    main(sys.argv[1])
