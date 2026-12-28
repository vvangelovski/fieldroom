#!/usr/bin/env python3
"""
The two proofs of ADR 7, on the installed app: it's used as a person would, with the system's own browser and its own
store for secrets, and killed in between.

    python3 tests/installed.py android <the .apk> results
    python3 tests/installed.py macos "/Applications/Fieldroom Gates.app" results
    dbus-run-session -- xvfb-run python3 tests/installed.py linux <the app's folder> results     # with an unlocked keyring

IDENTITY_PYTHON names a Python with identity/requirements.txt, by default .venv/bin/python. The people are made up, and
the identity service runs here on 127.0.0.1:8766.

- Android has to be an emulator without Google Play. Chrome's own data on it is erased, for its first-run pages.
- macOS uses the login keychain, and removes its entries afterwards. It locks a keychain only if DISPOSABLE_KEYCHAIN
  names one with the password "test" that is the default one, as in CI. Otherwise that scenario is untested.
- Linux is only for developing this. Its "browser" is identity/browser.py, so it proves nothing about one.
"""

import base64
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "renderers/tests")]
from device import Failure, wait  # noqa: E402

APP = "org.fieldroom.gates"
SERVICE = "http://127.0.0.1:8766"
PEOPLE = {"ana": "Ana Test", "boris": "Boris Test"}
KNOWN = {"kind", "account", "confirmed", "others", "note"}


class Untested(Exception):
    pass


def run(*command, check=True, **more):
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True, check=False, **more)  # noqa: S603
    if check and done.returncode:
        raise Failure(f"{command[0]}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


class Service:
    """The identity service, and what it saw."""

    def __init__(self):
        python = os.environ.get("IDENTITY_PYTHON") or HERE.parent / ".venv/bin/python"
        self.process = subprocess.Popen([str(python), str(HERE.parent / "identity/service.py"), "8766"], stdout=subprocess.PIPE)  # noqa: S603
        if not self.process.stdout.readline():
            raise SystemExit("the identity service doesn't start: see identity/requirements.txt")

    def get(self, path):
        with urllib.request.urlopen(f"{SERVICE}/{path}", timeout=10) as answer:  # noqa: S310
            return answer.read().decode()

    def asked(self, what):
        return [one["status"] for one in json.loads(self.get("seen")) if what in (one["grant"], one["path"])]

    def issued(self):
        return json.loads(self.get("issued"))

    def silent(self, silent):
        """It's still there, but answers nobody. Ending it would also make it forget."""
        self.process.send_signal(signal.SIGSTOP if silent else signal.SIGCONT)

    def end(self):
        self.silent(False)
        self.process.kill()


# What the platforms have of their own. The rest is from the renderer study's drivers.


def linux(package, service):
    from device_linux import Linux

    class Gates(Linux):
        damages = ("entry",)

        def __init__(self):
            super().__init__("a", package)
            self.page = self.home.with_suffix(".page")

        def install(self):
            super().install()
            self.forget()
            self.page.unlink(missing_ok=True)
            applications = self.home / "applications"
            applications.mkdir()
            script = applications / "browser.sh"
            script.write_text(f'#!/bin/sh\nprintf %s "$1" > {shlex.quote(str(self.page))}\n')
            script.chmod(0o755)
            (applications / "test-browser.desktop").write_text(
                f"[Desktop Entry]\nType=Application\nName=Test browser\nExec={script} %u\nMimeType=x-scheme-handler/http;\n")
            (applications / "mimeapps.list").write_text(
                "[Default Applications]\nx-scheme-handler/http=test-browser.desktop\n"
                f"x-scheme-handler/{APP}={APP}.desktop\n")

        def front(self):
            pass

        def browser_opens(self):
            wait("the page in the browser", self.page.exists, 20)

        def browser_answers(self, person, answer="allow"):
            page = self.page.read_text()
            self.page.unlink()
            self.send(run(sys.executable, HERE.parent / "identity/browser.py", page, person, answer))

        def give_up(self):
            self.browser_opens()
            self.page.unlink()
            self.tap("Cancel")

        def send(self, address):
            run("gio", "open", address, env=os.environ | {"XDG_DATA_HOME": str(self.home)})

        def entries(self):
            listed = subprocess.run(["secret-tool", "search", "--all", "service", APP],  # noqa: S603, S607
                                    capture_output=True, text=True, check=False)
            return re.findall(r"attribute\.username = (.*)", listed.stdout + listed.stderr)

        def forget(self):
            run("secret-tool", "clear", "service", APP, check=False)

        def lock(self):
            raise Untested("unlocking it takes a dialog of the desktop, and there's no desktop here")

        def unlock(self):
            pass

        def damage(self, how):
            raise Untested("only the desktop's own keyring could be damaged here")

        def places(self):
            return {"the app's data": b"".join(file.read_bytes() for file in self.home.rglob("*") if file.is_file())}

    return Gates()


def android(package, service):
    import device_android
    from device_android import Android, adb, shell

    device_android.FAMILY = APP
    chrome = "com.android.chrome"
    services = "com.google.android.gms"

    class Gates(Android):
        damages = ("entry", "file", "file gone")

        def __init__(self):
            super().__init__("a", package)
            adb("reverse", "tcp:8766", "tcp:8766")
            # In a new emulator they restart themselves within minutes. Chrome uses their fonts, so Android ends Chrome with
            # them, and the sign-in page is gone.
            shell("pm", "disable-user", "--user", "0", services)

        def leave(self):
            shell("pm", "enable", services)

        def install(self):
            super().install()
            shell("pm", "clear", chrome)
            # Its first start asks for an account and more. This is how its own tests avoid that.
            # In the emulator for Apple's processors Chrome 113 crashes 2 to 6 times per scenario with Vulkan, see crashes().
            # The one for x86-64 never did.
            vulkan = " --disable-features=Vulkan" if shell("getprop", "ro.product.cpu.abi") == "arm64-v8a" else ""
            shell(f"echo '_ --disable-fre --no-first-run --no-default-browser-check{vulkan}' > /data/local/tmp/chrome-command-line")
            shell("am", "set-debug-app", "--persistent", chrome)
            adb("logcat", "-b", "all", "-c", check=False)

        def front(self):
            pass

        def _in_browser(self, name):
            nodes = [self._read(node) for node in self._all(lambda package: package == chrome)]
            return next((node for node in nodes if name in node.name), None)

        def _what_is_open(self, name):
            shown = {}
            for node in self._all(lambda package: True):
                shown.setdefault(node["package"], []).append(node["text"] or node["description"])
            shown = {package: [text for text in texts if text] for package, texts in shown.items()}
            return f"{name!r} in Chrome. Shown: {shown}. The app's process: {self.pid()}. The service was asked: {service.get('seen')[-300:]}"

        def _press_in_browser(self, name):
            """Not while the tab is still sliding in, or the finger lands where the button no longer is."""
            def rests():
                before = self._in_browser(name)
                time.sleep(0.3)
                after = self._in_browser(name)
                return before and after and before.bounds == after.bounds and after

            self.press(wait(lambda: self._what_is_open(name), rests, 90, 0.1))

        def browser_opens(self):
            wait(lambda: self._what_is_open("the page"), lambda: self._in_browser("I am Ana Test"), 90, 0.3)
            self.browser = shell("dumpsys package com.android.chrome | grep -m1 versionName").strip()

        def browser_answers(self, person, answer="allow"):
            self._press_in_browser(f"I am {PEOPLE[person]}")
            self._press_in_browser("Allow Fieldroom" if answer == "allow" else "Refuse")

        def give_up(self):
            self.browser_opens()
            shell("input", "keyevent", "KEYCODE_BACK")

        def send(self, address):
            shell(f"am start -a android.intent.action.VIEW -c android.intent.category.BROWSABLE -d {shlex.quote(address)}")

        def crashes(self):
            """
            How often Chrome's process for graphics crashed since install(). After 6 of them Chrome ends itself, and the
            sign-in page with it: RecordProcessCrash() in content/browser/gpu/gpu_process_host.cc of Chromium 113.
            """
            events = shell("logcat", "-b", "events", "-d", check=False).splitlines()
            return sum("am_crash" in line and "com.android.chrome:privileged_process" in line for line in events)

        def told(self):
            """What Android itself says about who ended which process, task or screen."""
            lines = shell("logcat", "-b", "events,system,crash", "-d", "-v", "threadtime", check=False).splitlines()
            about = re.compile(r"am_(kill|proc_start|proc_died|crash|anr|clear)|wm_(finish|destroy|create|task|restart|pause|set_resumed)|FATAL|Force stopping|Killing|Clear data")
            return "\n".join(line for line in lines if about.search(line))

        def _files(self):
            return shell("find", f"/data/data/{APP}/shared_prefs", "-type", "f", check=False).splitlines()

        def _entries(self):
            return {file: shell("cat", file) for file in self._files() if "keyring" in file.lower()}

        def entries(self):
            """The names are in the clear, as the store's author says. What's stored isn't."""
            return re.findall(r'name="[^"]*(accounts|refresh:[\w-]+)[^"]*"', "\n".join(self._entries().values()))

        def forget(self):
            pass  # install() erases everything of the app.

        def lock(self):
            raise Untested("the key of the app doesn't depend on Android's lock screen, so it's never locked")

        def unlock(self):
            pass

        def damage(self, how):
            """An entry that its key can't decrypt, a file that makes no sense, or a key without its file."""
            files = self._entries()
            if not files:
                raise Failure(f"no store among {self._files()}")
            for file, text in files.items():
                if how == "file gone":
                    shell("rm", file)
                    continue
                if how == "entry":  # One letter, so it stays valid base64 and only the key notices.
                    entries = r'(<string name="[^"]*(?:accounts|refresh:)[^>]*>[^<]{40})([^<])'
                    broken = re.sub(entries, lambda found: found[1] + ("B" if found[2] == "A" else "A"), text)
                else:
                    broken = re.sub(r"(<string [^>]*>)([^<]+)", lambda found: found[1] + found[2][::-1], text)
                if broken == text:
                    raise Failure("nothing to damage")
                subprocess.run(["adb", "shell", f"cat > {file}"], input=broken.encode(), check=True)  # noqa: S603, S607

        def places(self):
            return {
                "the app's data": adb("exec-out", f"cd /data/data/{APP} && find . -type f | grep -v /lib/ | xargs cat", check=False),
                "Android's log": adb("logcat", "-d", check=False),
            }

    return Gates()


def macos(package, service):
    import device_macos
    from device_macos import MacOS

    device_macos.FAMILY = APP

    class Gates(MacOS):
        damages = ("entry",)
        started = time.strftime("%Y-%m-%d %H:%M:%S")

        def __init__(self):
            super().__init__("a", package)
            if self.home.exists():
                raise SystemExit(f"{self.home} was there before: look at it, and move it away")

        def install(self):
            super().install()
            self.forget()

        def front(self):
            self.ask("front")
            time.sleep(0.5)

        def _browser(self):
            """The one that this Mac opens pages with. Only a page of ours is looked for in it."""
            for name in ("Safari", "Google Chrome", "Firefox", "Arc"):
                if pid := run("pgrep", "-x", name, check=False):
                    yield name, int(pid.split()[0])

        def _in_browser(self, name, exact=False):
            for browser, pid in self._browser():
                self.ask("listen", pid=pid)
                for node in self.ask("tree", pid=pid)["nodes"]:
                    said = node["title"] or node["description"]
                    if node["raw"] == "AXButton" and (said == name if exact else name in said):
                        self.browser = browser
                        return node | {"pid": pid}
            return None

        def _what_is_open(self):
            """What else is open in somebody's own browser is none of our business, and stays out of the output."""
            open_ = {browser: [f"{node['raw']} {node['title'] or node['description'] or node['value']}"[:80]
                               for node in self.ask("tree", pid=pid)["nodes"]][-40:] if os.environ.get("DISPOSABLE_KEYCHAIN") else "not said"
                     for browser, pid in self._browser()}
            front = run("lsappinfo", "info", "-only", "name", run("lsappinfo", "front", check=False).strip(), check=False).strip()
            return (f"the page in the browser. In front: {front}. The service was asked: {service.get('seen')[-300:]}. "
                    f"The app: {[node.name for node in self.nodes() if node.name]}. Browsers: {open_}")

        def _press_in_browser(self, name, exact=False, seconds=60):
            node = wait(f"the button {name!r} in the browser", lambda: self._in_browser(name, exact), seconds, 0.5)
            self.ask("front", pid=node["pid"])
            time.sleep(0.5)
            left, top, right, bottom = (self._in_browser(name, exact) or node)["bounds"]
            self.ask("click", x=(left + right) / 2, y=(top + bottom) / 2)

        def browser_opens(self):
            wait(self._what_is_open, lambda: self._in_browser("I am Ana Test"), 60, 0.5)

        def browser_answers(self, person, answer="allow"):
            self._press_in_browser(f"I am {PEOPLE[person]}")
            self._press_in_browser("Allow Fieldroom" if answer == "allow" else "Refuse")
            # The browser may ask whether the page may open the app. It's the person's to say, and here it's ours.
            end = time.monotonic() + 6
            while time.monotonic() < end and self.waiting():
                for name in ("Allow", "Open Fieldroom Gates", "Open"):
                    if self._in_browser(name, exact=True):
                        self._press_in_browser(name, exact=True, seconds=1)
                        break
                time.sleep(0.3)

        def waiting(self):
            return self.find("Continue in your browser")

        def give_up(self):
            self.browser_opens()
            self.front()
            self.tap("Cancel")

        def send(self, address):
            run("open", address)

        def entries(self):
            found = []
            for name in ("accounts", "refresh:test-ana", "refresh:test-boris"):
                if run("security", "find-generic-password", "-s", APP, "-a", name, check=False):
                    found.append(name)
            return found

        def forget(self):
            for name in self.entries():
                run("security", "delete-generic-password", "-s", APP, "-a", name)

        def _disposable(self):
            keychain = os.environ.get("DISPOSABLE_KEYCHAIN", "")
            if not keychain or Path(keychain).name not in run("security", "default-keychain"):
                raise Untested("it would lock the login keychain of whoever uses this Mac")
            return keychain

        def lock(self):
            run("security", "lock-keychain", self._disposable())

        def unlock(self):
            run("security", "unlock-keychain", "-p", "test", self._disposable())

        def damage(self, how):
            """Not the keychain, but an entry that has no sense. macOS gives it to the app without a question only if it's
            in the entry's list of apps and of signatures, and only the keychain's password can write the second."""
            keychain = self._disposable()
            for name in self.entries():
                run("security", "delete-generic-password", "-s", APP, "-a", name)
            app = next((self.package / "Contents/MacOS").iterdir())
            run("security", "add-generic-password", "-s", APP, "-a", "accounts", "-w", "{", "-T", app, keychain)
            signed = subprocess.run(["codesign", "-dvvv", app], capture_output=True, text=True, check=False).stderr  # noqa: S603, S607
            hashed = re.search(r"^CDHash=(\w+)", signed, re.MULTILINE)
            signature = f"cdhash:{hashed[1]}" if hashed else "unsigned:"
            run("security", "set-generic-password-partition-list", "-S", f"apple-tool:,{signature}", "-s", APP, "-a", "accounts",
                "-k", "test", keychain)

        def places(self):
            log = run("log", "show", "--start", self.started, "--predicate", f'process == "{self.process_name()}"', check=False)
            files = [file for folder in (self.home, Path.home() / "Library/Caches" / APP) for file in folder.rglob("*")]
            preferences = Path.home() / f"Library/Preferences/{APP}.plist"
            files += [preferences] if preferences.exists() else []
            return {"the app's data": b"".join(file.read_bytes() for file in files if file.is_file()), "the system's log": log.encode()}

        def process_name(self):
            return next((self.package / "Contents/MacOS").iterdir()).name

    return Gates()


class Person:
    """Uses the app, and says what they saw."""

    def __init__(self, device, service):
        self.device, self.service = device, service

    def fresh(self):
        self.device.unlock_if_ours()
        self.device.install()
        self.device.start()
        self.says("Signed out")

    def says(self, *texts, seconds=20):
        for text in texts:
            self.device.see(text, seconds=seconds)

    def press(self, button):
        self.device.front()
        self.device.tap(button)

    def restart(self):
        before = self.device.pid()
        self.device.kill()
        self.device.start()
        if self.device.pid() == before:
            raise Failure("it's the same process")

    def sign_in(self, person, button="Sign in"):
        self.press(button)
        self.device.browser_opens()
        self.device.browser_answers(person)
        self.says(f"Signed in as {PEOPLE[person]}, confirmed")

    def check(self):
        self.press("Check with the service")

    def screen_knows(self):
        shown = self.device.see(contains="This screen knows: ").name.split(": ", 1)[1]
        return json.loads(shown)


def sign_in_and_restart(person):
    """Signs in, is killed, restores it, uses it, and is killed again."""
    person.fresh()
    person.sign_in("ana")
    known = person.screen_knows()
    if set(known) != KNOWN or set(known["account"]) != {"id", "name"}:
        raise Failure(f"the screen knows {known}")
    if sorted(set(person.device.entries())) != ["accounts", "refresh:test-ana"]:
        raise Failure(f"stored: {person.device.entries()}")
    person.restart()
    person.says("Signed in as Ana Test, not checked yet")
    person.check()
    person.says("Signed in as Ana Test, confirmed")
    # The service replaced the token. The new one has to be the stored one.
    person.restart()
    person.check()
    person.says("Signed in as Ana Test, confirmed")
    return {"codes": person.service.asked("authorization_code"), "screen": known}


def offline_restart(person):
    """Without an answer from the service, a restarted app still knows who it is, and can sign out."""
    person.fresh()
    person.sign_in("ana")
    person.device.kill()
    person.service.silent(True)
    try:
        person.device.start()
        person.says("Signed in as Ana Test, not checked yet")
        person.check()
        person.says("The identity service didn’t answer", "Signed in as Ana Test, not checked yet", seconds=40)
        person.press("Sign out")
        person.says("Signed out", seconds=40)
    finally:
        person.service.silent(False)
    if person.device.entries():
        raise Failure(f"still stored: {person.device.entries()}")


def sign_out(person):
    """Removes the secret here and ends it at the service. A restart brings nothing back."""
    person.fresh()
    person.sign_in("ana")
    before = len(person.service.asked("/o/revoke_token/"))
    person.press("Sign out")
    person.says("Signed out")
    if person.device.entries():
        raise Failure(f"still stored: {person.device.entries()}")
    wait("the service to hear of it", lambda: len(person.service.asked("/o/revoke_token/")) == before + 1)
    person.restart()
    person.says("Signed out")


def two_accounts(person):
    """Each has a secret of their own, and signing one out leaves the other."""
    person.fresh()
    person.sign_in("ana")
    person.sign_in("boris", "Sign in as somebody else")
    person.restart()
    person.says("Signed in as Boris Test, not checked yet")
    person.press("Use Ana Test")
    person.says("Signed in as Ana Test, not checked yet")
    person.check()
    person.says("Signed in as Ana Test, confirmed")
    person.press("Sign out")
    person.says("Signed out")
    if sorted(set(person.device.entries())) != ["accounts", "refresh:test-boris"]:
        raise Failure(f"stored: {person.device.entries()}")
    person.press("Use Boris Test")
    person.check()
    person.says("Signed in as Boris Test, confirmed")
    if person.device.find("Use Ana Test"):
        raise Failure("Ana is still offered")


def cancel_and_refuse(person):
    """Giving up and refusing leave nobody signed in, and the next try works."""
    person.fresh()
    person.press("Sign in")
    person.device.give_up()
    person.says("Signed out", "Cancelled")
    person.press("Sign in")
    person.device.browser_opens()
    person.device.browser_answers("ana", "refuse")
    person.says("Signed out", "Refused in the browser")
    person.sign_in("ana")


def wrong_callbacks(person):
    """An answer that nobody waits for, a forged one and one from before change nothing."""
    person.fresh()
    codes = len(person.service.asked("authorization_code"))
    person.device.send(f"{APP}:/signed-in?code=forged&state=forged")
    time.sleep(2 * person.device.slow)
    person.says("Signed out")
    person.press("Sign in")
    person.device.browser_opens()
    person.device.send(f"{APP}:/signed-in?code=forged&state=forged")
    person.says("Signed out", "The answer from the browser doesn’t belong to this sign-in")
    if len(person.service.asked("authorization_code")) != codes:
        raise Failure("the forged code was sent to the service")

    person.sign_in("ana")
    used = person.service.get("last-callback")
    person.device.send(used)
    time.sleep(2 * person.device.slow)
    person.says("Signed in as Ana Test, confirmed")
    person.press("Sign in as somebody else")
    person.device.browser_opens()
    person.device.send(used)
    person.says("Signed in as Ana Test, confirmed", "The answer from the browser doesn’t belong to this sign-in")
    if len(person.service.asked("authorization_code")) != codes + 1:
        raise Failure("a code was used again")


def locked_store(person):
    """A locked store asks for unlocking, signs nobody in or out, and works again afterwards."""
    person.fresh()
    person.sign_in("ana")
    person.device.kill()
    person.device.lock()
    try:
        person.device.start()
        person.says("Locked", "The system’s store for secrets is locked")
        if person.device.find(contains="Signed in as"):
            raise Failure("it says that somebody is signed in")
    finally:
        person.device.unlock()
    person.press("Unlock")
    person.says("Signed in as Ana Test, not checked yet")
    person.check()
    person.says("Signed in as Ana Test, confirmed")


def damaged_store(person):
    """What can't be read any more is said, and signing in works again."""
    for how in person.device.damages:
        person.fresh()
        person.sign_in("ana")
        person.device.kill()
        person.device.damage(how)
        person.device.start()
        person.says("Signed out", "What was stored can’t be read any more. Please sign in again")
        person.sign_in("ana")
        person.restart()
        person.says("Signed in as Ana Test, not checked yet")
    return list(person.device.damages)


def no_plaintext(person):
    """None of the tokens that were ever given is in the app's files, in a log or on the screen."""
    person.fresh()
    person.sign_in("ana")
    person.check()
    person.says("Signed in as Ana Test, confirmed")
    tokens = person.service.issued()
    places = person.device.places() | {"the screen": " ".join(node.name for node in person.device.nodes()).encode()}
    found = [place for place, content in places.items() if any(token.encode() in content for token in tokens)]
    if found or not tokens:
        raise Failure(f"{len(tokens)} tokens, found in {found}")
    return {"tokens": len(tokens), "bytes looked at": {place: len(content) for place, content in places.items()}}


SCENARIOS = {
    "sign-in": sign_in_and_restart, "offline": offline_restart, "sign-out": sign_out, "accounts": two_accounts,
    "cancel": cancel_and_refuse, "callbacks": wrong_callbacks, "locked": locked_store, "damaged": damaged_store,
    "no-plaintext": no_plaintext,
}


def main(platform, package, results, *wanted):
    results = Path(results)
    results.mkdir(parents=True, exist_ok=True)
    service = Service()
    said, device = {}, None
    try:
        device = {"linux": linux, "android": android, "macos": macos}[platform](package, service)

        def unlock_if_ours():
            try:
                device.unlock()
            except Untested:
                pass

        device.unlock_if_ours = unlock_if_ours
        person = Person(device, service)
        for count, scenario in enumerate(wanted or SCENARIOS):
            name = f"{scenario} {count + 1}" if wanted.count(scenario) > 1 else scenario  # A repeat hides no failure.
            try:
                said[name] = {"result": "pass", "seen": SCENARIOS[scenario](person)}
            except Untested as why:
                said[name] = {"result": "untested", "why": str(why)}
            except Exception as error:  # noqa: BLE001
                said[name] = {"result": "fail", "why": f"{type(error).__name__}: {error}"}
                traceback.print_exc()
                try:
                    device.picture(results / f"{name}-failed.png")
                except Exception as also:  # noqa: BLE001
                    print(f"no picture: {also}")
                if told := getattr(device, "told", None):
                    (results / f"{name}-failed.log").write_text(told() + "\n")
                    print("\n".join(told().splitlines()[-80:]), flush=True)
                    if (picture := results / f"{name}-failed.png").exists():  # An emulator's, so there's nobody's screen on it.
                        print(f"picture {base64.b64encode(picture.read_bytes()).decode()}", flush=True)
            print(f"{said[name]['result']:9} {name}: {said[name].get('why') or SCENARIOS[scenario].__doc__}", flush=True)
            if crashes := getattr(device, "crashes", None):
                said[name]["browser_crashes"] = crashes()
                print(f"{'':9} Chrome's process for graphics crashed {said[name]['browser_crashes']} times", flush=True)
        device.unlock_if_ours()
        device.install()  # Leaves nothing of ours behind.
        browser = getattr(device, "browser", None)
        (results / "gates.json").write_text(json.dumps({"platform": platform, "browser": browser, "scenarios": said}, indent=1) + "\n")
    finally:
        service.end()
        if leave := getattr(device, "leave", None):
            leave()
    raise SystemExit(any(one["result"] == "fail" for one in said.values()))


if __name__ == "__main__":
    if len(sys.argv) < 4 or sys.argv[1] not in ("linux", "android", "macos"):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
