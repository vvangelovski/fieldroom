"""
macOS, through the Accessibility API, and with real keys and clicks. device_macos.swift does it.
The app has to be in /Applications already.
"""

import json
import os
import plistlib
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from device import Desktop, Failure, Node, wait

ROLES = {
    "AXButton": "button", "AXRadioButton": "radio", "AXTextArea": "field", "AXTextField": "field",
    "AXStaticText": "text", "AXHeading": "heading", "AXGroup": "group", "AXRadioGroup": "group",
}
COMMAND, OPTION = 1 << 20, 1 << 19
KEYS = {"tab": (48, 0), "down": (125, 0), "space": (49, 0), "end": (125, COMMAND), "paste": (9, COMMAND)}


class MacOS(Desktop):
    platform = "macos"
    memory_metric = "physical footprint from proc_pid_rusage"

    def __init__(self, candidate, package):
        super().__init__(candidate, Path(package).resolve())
        self.identifier = plistlib.loads((self.package / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"]
        assert self.identifier.startswith("org.fieldroom.renderer"), self.identifier
        self.home = Path.home() / "Library/Application Support" / self.identifier
        self._pid = None
        helper = Path(tempfile.mkdtemp()) / "device"
        subprocess.run(["swiftc", "-O", "-o", helper, Path(__file__).with_suffix(".swift")], check=True)  # noqa: S603, S607
        self.helper = subprocess.Popen([helper], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)  # noqa: S603
        self._answer()

    def _answer(self):
        answer = json.loads(self.helper.stdout.readline())
        if "error" in answer:
            raise Failure(answer["error"])
        return answer

    def ask(self, what, **more):
        self.helper.stdin.write(json.dumps({"do": what, "pid": self._pid or 0} | more) + "\n")
        self.helper.stdin.flush()
        return self._answer()

    def install(self):
        self.kill()
        shutil.rmtree(self.home, ignore_errors=True)

    def start(self):
        self._pid = self.ask("launch", path=str(self.package))["pid"]
        self.ask("front")

        def listens():
            # An app that's still starting misses it, so again until there's something to read.
            if any(node.name for node in self.nodes() if node.role in ("button", "heading")
                   and node.raw != "AXButton AXCloseButton"):
                return True
            self.ask("listen")
            time.sleep(0.2)
            return False

        wait("something to read", listens, 30)
        return self._pid

    def pid(self):
        if self._pid is None:
            return None
        try:
            os.kill(self._pid, 0)
        except ProcessLookupError:
            return None
        return self._pid

    def kill(self):
        if self.pid():
            os.kill(self._pid, signal.SIGKILL)
            wait("the process to go", lambda: not self.pid())

    def nodes(self):
        found = []
        for raw in self.ask("tree")["nodes"]:
            role = ROLES.get(raw["raw"], "other")
            name = raw["description"] or raw["title"]
            if raw["subrole"] == "AXHeading":
                role = "heading"
            if role == "field":
                name = name or raw["placeholder"]
            elif role in ("text", "heading"):
                name = name or raw["value"]
            found.append(Node(
                role, name, " ".join(filter(None, [raw["raw"], raw["subrole"]])), raw["value"], checked=raw["checked"],
                focused=raw["focused"], enabled=raw["enabled"], bounds=tuple(raw["bounds"])))
        return found

    def diagnose(self):
        return "\n".join(json.dumps(raw, ensure_ascii=False) for raw in self.ask("tree")["nodes"][:60])

    def press(self, node):
        left, top, right, bottom = node.bounds
        self.ask("click", x=(left + right) / 2, y=(top + bottom) / 2)

    def key(self, name):
        code, flags = KEYS[name]
        self.ask("key", code=code, flags=flags)

    def type(self, text):
        self.ask("type", text=text)

    def paste(self, text):
        self.ask("copy", text=text)
        self.key("paste")

    def compose(self):
        """An accent first and its letter next, which is how a text is composed on a Mac's US keyboard."""
        self.ask("key", code=14, flags=OPTION)
        time.sleep(0.3)
        half = self.notes().value
        self.ask("key", code=14, flags=0)
        whole = wait("the composed letter", lambda: (n := self.notes()) and n.value.endswith("é") and n.value)
        return f"While composing {half[-1:]!r}, then {whole[-1:]!r}"

    def picture(self, path):
        subprocess.run(["screencapture", "-x", str(path)], check=True)  # noqa: S603, S607

    def memory(self):
        return self.ask("footprint")["bytes"]
