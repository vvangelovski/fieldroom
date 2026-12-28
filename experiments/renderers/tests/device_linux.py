"""
Linux, through AT-SPI, what Orca uses, and xdotool. Run it in `dbus-run-session -- xvfb-run`.
Needs python3-gi, gir1.2-atspi-2.0, at-spi2-core, xdotool, xclip and imagemagick.
"""

import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import gi

gi.require_version("Atspi", "2.0")
from device import Desktop, Node, wait  # noqa: E402
from gi.repository import Atspi, GLib  # noqa: E402

ROLES = {
    "push button": "button", "button": "button", "radio button": "radio", "text": "field", "entry": "field",
    "label": "text", "static": "text", "heading": "heading", "header": "heading",
    "radio group": "group", "grouping": "group", "status bar": "text", "notification": "text",
}
KEYS = {"tab": "Tab", "down": "Down", "space": "space", "end": "ctrl+End", "paste": "ctrl+v"}


class Linux(Desktop):
    platform = "linux"
    memory_metric = "PSS from /proc/<pid>/smaps_rollup"

    def __init__(self, candidate, package):
        super().__init__(candidate, Path(package).resolve())  # The app's folder.
        self.executable = next(
            file for file in sorted(self.package.iterdir()) if file.is_file() and os.access(file, os.X_OK) and ".so" not in file.name
        )
        self.home = Path(tempfile.mkdtemp())
        self.process = None
        self.positions = candidate == "a"

    def install(self):
        self.kill()
        shutil.rmtree(self.home, ignore_errors=True)
        self.home.mkdir()

    def start(self):
        environment = os.environ | {"XDG_DATA_HOME": str(self.home), "GTK_A11Y": "atspi"}
        environment.pop("WAYLAND_DISPLAY", None)
        self.process = subprocess.Popen(  # noqa: S603
            [self.executable], env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.root = wait("the app in the accessibility tree", self._find_root, 30)
        window = wait("the window", self._windows)[-1]
        subprocess.run(["xdotool", "windowfocus", "--sync", window], check=True)  # noqa: S603, S607
        return self.process.pid

    def _windows(self):
        command = ["xdotool", "search", "--onlyvisible", "--pid", str(self.process.pid)]
        return subprocess.run(command, capture_output=True, text=True, check=False).stdout.split()  # noqa: S603

    def _find_root(self):
        try:
            desktop = Atspi.get_desktop(0)
            for index in range(desktop.get_child_count()):
                app = desktop.get_child_at_index(index)
                if app and app.get_process_id() == self.process.pid and app.get_child_count():
                    return app
        except GLib.Error:
            pass
        return None

    def pid(self):
        return self.process.pid if self.process and self.process.poll() is None else None

    def kill(self):
        if self.pid():
            self.process.send_signal(signal.SIGKILL)
            self.process.wait()

    def nodes(self):
        found = []
        self._walk(self.root, found)
        return found

    def _walk(self, node, found):
        children = []
        try:
            node.clear_cache()
            children = [node.get_child_at_index(index) for index in range(node.get_child_count())]
            found.append(self._read(node))
        except GLib.Error:
            pass  # It has gone meanwhile.
        for child in children:
            if child:
                self._walk(child, found)

    def _read(self, node):
        raw = node.get_role_name()
        states = node.get_state_set()
        name = node.get_name() or ""
        role = ROLES.get(raw, "other")
        if raw == "panel" and name:
            role = "text"  # Flutter's plain text.
        value = ""
        if role == "field" or (role == "text" and not name):
            text = node.get_text_iface()
            value = Atspi.Text.get_text(node, 0, Atspi.Text.get_character_count(node)) if text else ""
        if role == "field" and not states.contains(Atspi.StateType.EDITABLE):
            role, name = "text", name or value
        if role == "text" and not name:
            name = value
        # Flutter 3.50 asks itself over D-Bus where its window is, and hangs until that times out.
        placed = self.positions and node.get_component_iface()
        box = Atspi.Component.get_extents(node, Atspi.CoordType.WINDOW) if placed else None
        return Node(
            role, name, raw, value,
            checked=states.contains(Atspi.StateType.CHECKED), focused=states.contains(Atspi.StateType.FOCUSED),
            enabled=states.contains(Atspi.StateType.ENABLED),
            bounds=(box.x, box.y, box.x + box.width, box.y + box.height) if box else (0, 0, 0, 0), handle=node)

    def is_above(self, first, second):
        if self.positions:
            return super().is_above(first, second)
        # Flutter's focus goes by where things are, so Tab from the first gets to the second at once.
        self.press(first)
        wait("the focus", lambda: (n := self.find(first.name, first.role)) and n.focused)
        return len(self.tab_to(lambda node: node.name != first.name)) == 1 and bool(
            (n := self.find(second.name, second.role)) and n.focused
            or any(node.focused and node.role == second.role for node in self.nodes()))

    def press(self, node):
        if not self.positions:  # As a screen reader does it, because the pointer has nowhere to go.
            Atspi.Action.do_action(node.handle, 0)
            time.sleep(0.1)
            return
        left, top, right, bottom = node.bounds
        window = self._windows()[-1]
        subprocess.run(["xdotool", "mousemove", "--window", window, str((left + right) // 2),  # noqa: S603, S607
                        str((top + bottom) // 2), "click", "1"], check=True)
        time.sleep(0.1)

    def key(self, name):
        subprocess.run(["xdotool", "key", "--clearmodifiers", KEYS[name]], check=True)  # noqa: S603, S607

    def type(self, text):
        subprocess.run(["xdotool", "type", "--delay", "20", text], check=True)  # noqa: S603, S607

    def paste(self, text):
        subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True)  # noqa: S607
        self.key("paste")

    def picture(self, path):
        subprocess.run(["import", "-window", "root", str(path)], check=True)  # noqa: S603, S607

    def memory(self):
        rollup = Path(f"/proc/{self.pid()}/smaps_rollup").read_text()
        return int(next(line for line in rollup.splitlines() if line.startswith("Pss:")).split()[1]) * 1024
