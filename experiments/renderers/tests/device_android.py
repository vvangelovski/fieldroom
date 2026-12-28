"""
Android, through adb and the nodes that TalkBack gets. It wants an emulator without Google Play,
because it looks into the app's data as root, and one connected device. `python3 tests/installed.py`
removes the experiment's own apps from it first.
"""

import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager

from device import Device, Failure, Node, wait

FAMILY = "org.fieldroom.renderer"
ROLES = {
    "android.widget.Button": "button", "android.widget.RadioButton": "radio", "android.widget.EditText": "field",
    "android.widget.TextView": "text", "android.widget.RadioGroup": "group",
}
KEYS = {"tab": "KEYCODE_TAB", "down": "KEYCODE_DPAD_DOWN", "space": "KEYCODE_SPACE", "end": "KEYCODE_MOVE_END"}


def adb(*command, check=True):
    result = subprocess.run(["adb", *command], capture_output=True, check=False)  # noqa: S603, S607
    if check and result.returncode:
        raise Failure(f"adb {' '.join(command)}: {result.stderr.decode()}{result.stdout.decode(errors='replace')}")
    return result.stdout


def shell(*command, check=True):
    return adb("shell", *command, check=check).decode(errors="replace").strip()


class Android(Device):
    platform = "android"
    memory_metric = "PSS from dumpsys meminfo"
    slow = 3

    def __init__(self, candidate, package):
        super().__init__(candidate, package)
        adb("root")
        adb("wait-for-device")
        adb("reverse", "tcp:8765", "tcp:8765")
        self.app = None
        self.install()
        self.activity = shell("cmd", "package", "resolve-activity", "--brief", self.app).splitlines()[-1]
        self.data = None

    def install(self):
        """Without any data. The package itself stays the same, and stays installed after the first time."""
        if self.app:
            self.kill()
            shell("pm", "clear", self.app)
            return
        for line in shell("pm", "list", "packages", FAMILY).splitlines():
            adb("uninstall", line.removeprefix("package:"))
        adb("install", self.package)
        self.app = shell("pm", "list", "packages", FAMILY).removeprefix("package:")
        # The emulator says that it has a hardware keyboard, which keeps the one on the screen away.
        shell("settings", "put", "secure", "show_ime_with_hard_keyboard", "0")

    def start(self):
        shell("am", "start-activity", "-n", self.activity)
        return wait("the process", self.pid, 60)

    def pid(self):
        return shell("pidof", self.app, check=False) or None

    def kill(self):
        """The system ends the process at once, as when it's short of memory. The app isn't asked."""
        shell("am", "force-stop", self.app)
        wait("the process to go", lambda: not self.pid())

    def dump(self):
        shell("rm", "-f", "/sdcard/window.xml")
        # It waits until nothing moves, so sometimes there's none.
        text = shell("uiautomator dump /sdcard/window.xml > /dev/null 2>&1; cat /sdcard/window.xml", check=False)
        try:
            return ET.fromstring(text)  # noqa: S314
        except ET.ParseError:
            return ET.Element("nothing")

    def nodes(self):
        return [self._read(node) for node in self.dump().iter("node") if node.get("package") == self.app]

    def _spoken(self, node):
        """TalkBack names a control without a text of its own after the texts in it."""
        own = node.get("content-desc") or node.get("text")
        inside = (self._spoken(child) for child in node if child.get("focusable") != "true")
        return own or (" ".join(filter(None, inside)) if ROLES.get(node.get("class")) in ("button", "radio") else "")

    def _read(self, node):
        role = ROLES.get(node.get("class"), "other")
        name = self._spoken(node)
        value = ""
        if role == "field":
            value = node.get("text")
            name = node.get("content-desc") or node.get("hint") or ""
            if name and value == name:
                value = ""  # Android shows a hint as the text of an empty field.
        elif role == "other" and name:
            role = "text"
        return Node(
            role, name, node.get("class"), value,
            checked=node.get("checked") == "true", focused=node.get("focused") == "true",
            enabled=node.get("enabled") == "true",
            bounds=tuple(map(int, re.findall(r"-?\d+", node.get("bounds")))))

    def reveal(self, name, role, contains):
        """Only what can be seen is in the tree, so it scrolls: down, down, then up again."""
        for step in (0, -1, -1, 1, 1):
            if step:
                middle, by = 1100, 500 * step
                shell("input", "swipe", "1000", str(middle - by // 2), "1000", str(middle + by // 2), "250")
            if found := self.find(name, role, contains):
                return found
        return None

    def press(self, node):
        left, top, right, bottom = node.bounds
        shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))

    def key(self, name):
        shell("input", "keyevent", KEYS[name])

    def type(self, text):
        shell("input", "text", shlex.quote(text.replace(" ", "%s")))

    def picture(self, path):
        path.write_bytes(adb("exec-out", "screencap", "-p"))

    # Of the touch screen's own

    def keyboard(self):
        return "mInputShown=true" in shell("dumpsys", "input_method")

    def keyboard_top(self):
        found = re.search(r"mName=InputMethod.*?frame=\[\d+,(\d+)\]", shell("dumpsys", "window", "InputMethod"), re.S)
        source = re.search(r"type=ime.*?frame=\[\d+,(\d+)\]", shell("dumpsys", "window"), re.S)
        return int((source or found).group(1)) if source or found else None

    def touch(self, text, saved, picture):
        shell("settings", "put", "secure", "show_ime_with_hard_keyboard", "1")
        seen = {}
        try:
            self.press(self.see_notes())
            wait("the software keyboard", self.keyboard, 30)
            time.sleep(1)
            field, top = self.see_notes(), self.keyboard_top()
            seen["the field and the keyboard's top"] = [field.bounds, top]
            if top and field.bounds[1] >= top:
                raise Failure(f"the keyboard is over the notes: {seen}")
            # A key of the keyboard on the screen: where q is on the emulator's, in its first row.
            if top:
                self._tap_keys(top)
                typed = self.see_notes().value
                seen["typed by finger"] = typed
                if not typed:
                    raise Failure("the keys on the screen typed nothing")
                self.type(" " + text)
                self.notes_are(typed + " " + text)
            else:
                self.type(text)
            picture("keyboard")
            final = self.see_notes().value
            shell("input", "keyevent", "KEYCODE_BACK")
            wait("the software keyboard to go", lambda: not self.keyboard(), 30)
            self.see(saved)
            process = self.pid()

            shell("settings", "put", "system", "accelerometer_rotation", "0")
            shell("settings", "put", "system", "user_rotation", "1")
            time.sleep(2)
            self.notes_are(final)
            picture("rotated")
            shell("settings", "put", "system", "user_rotation", "0")
            time.sleep(2)
            shell("input", "keyevent", "KEYCODE_HOME")
            time.sleep(2)
            self.start()
            self.notes_are(final)
            if process != self.pid():
                raise Failure("turning or resuming it started another process")
            self.tap("Check observers")
            self.see(contains="observers: 1")
            self.kill()
            self.start()
            self.notes_are(final)
            self.see(saved)
            if self.chosen() != ["Needs repair"]:
                raise Failure(f"chosen: {self.chosen()}")
        finally:
            shell("settings", "put", "system", "user_rotation", "0")
            shell("settings", "put", "secure", "show_ime_with_hard_keyboard", "0")
        return seen | {"after turning, resuming and killing": final, "observers": 1}

    def _tap_keys(self, top):
        """Three keys of the first row of letters. Its place depends on the keyboard, so it tries."""
        width, height = map(int, re.findall(r"\d+", shell("wm", "size"))[:2])
        for share in (0.28, 0.35, 0.22, 0.42):
            for column in (0.05, 0.25, 0.45):
                shell("input", "tap", str(int(width * column)), str(int(top + (height - top) * share)))
            time.sleep(1)
            if self.see_notes().value:
                return

    # The package and the store

    def digest(self):
        path = shell("pm", "path", self.app).splitlines()[0].removeprefix("package:")
        return shell("sha256sum", path).split()[0]

    def contains(self, text):
        with zipfile.ZipFile(self.package) as whole:
            return any(text.encode() in whole.read(name) for name in whole.namelist())

    def installed_size(self):
        path = shell("pm", "path", self.app).splitlines()[0].removeprefix("package:")
        return int(shell("du", "-sk", path.rsplit("/", 1)[0]).split()[0]) * 1024

    def memory(self):
        return int(re.search(r"TOTAL PSS:\s+(\d+)", shell("dumpsys", "meminfo", self.app)).group(1)) * 1024

    def folder(self):
        # Not kept: clearing an app's data gives it nothing new, but it's cheap to look.
        found = wait("the store", lambda: shell("find", f"/data/data/{self.app}", "-name", "drafts.sqlite3", check=False), 30)
        return found.splitlines()[0].rsplit("/", 2)[0]

    def pull(self, name):
        path = f"{self.folder()}/{name}"
        if shell(f"test -e {path} && echo yes", check=False) != "yes":
            return None
        return adb("exec-out", "cat", path)

    def push(self, name, raw):
        path = f"{self.folder()}/{name}"
        subprocess.run(["adb", "shell", f"cat > {path}"], input=raw, check=True)  # noqa: S603, S607
        self._give_back()

    def _give_back(self):
        """What root made in the app's folder is the app's again, for Linux and for SELinux."""
        user = shell("stat", "-c", "%u", f"/data/data/{self.app}")
        shell("chown", "-R", f"{user}:{user}", self.folder())
        shell("restorecon", "-R", f"/data/data/{self.app}")

    @contextmanager
    def lock(self):
        """Another process holds SQLite's write lock, which is a real reason for a save to wait or fail."""
        store = f"{self.folder()}/fieldroom/drafts.sqlite3"
        holder = subprocess.Popen(["adb", "shell", "sqlite3", store], stdin=subprocess.PIPE, stdout=subprocess.PIPE)  # noqa: S603, S607
        holder.stdin.write(b"PRAGMA busy_timeout = 5000;\nBEGIN IMMEDIATE;\nSELECT 'held';\n")
        holder.stdin.flush()
        while (line := holder.stdout.readline().strip()) != b"held":
            if not line and holder.poll() is not None:
                raise Failure("the store couldn't be locked")
        self._give_back()
        try:
            yield
        finally:
            holder.stdin.write(b"ROLLBACK;\n.quit\n")
            holder.stdin.close()
            holder.wait(30)
