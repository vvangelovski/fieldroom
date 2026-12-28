"""What every platform's driver gives to the scenarios: an installed app, seen as a screen reader does."""

import hashlib
import sqlite3
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Node:
    """One thing in the platform's accessibility tree. `role` is one of ours, `raw` the platform's."""

    role: str  # button, radio, field, text, heading, group or other
    name: str
    raw: str
    value: str = ""
    checked: bool = False
    focused: bool = False
    enabled: bool = True
    bounds: tuple = (0, 0, 0, 0)  # left, top, right, bottom
    handle: object = field(default=None, repr=False)


class Failure(AssertionError):
    pass


def wait(what, look, seconds=20, pause=0.05):
    """What `look` returns, as soon as that's something."""
    end = time.monotonic() + seconds
    while True:
        if found := look():
            return found
        if time.monotonic() > end:
            raise Failure(f"waited {seconds} s for {what() if callable(what) else what}")
        time.sleep(pause)


class Lock:
    """Lets go once, at the end or earlier."""

    def __init__(self, let_go):
        self._let_go = let_go
        self._once = threading.Lock()

    def release(self):
        with self._once:
            let_go, self._let_go = self._let_go, lambda: None
            let_go()

    def release_after(self, seconds):
        threading.Timer(seconds, self.release).start()


class Device:
    """
    A platform implements: install, start, kill, pid, nodes, press, key, type, picture, digest,
    installed_size, memory, folder, pull, push and lock. The rest is the same everywhere.
    """

    platform = ""
    memory_metric = ""
    slow = 1  # How much longer than on a desktop things may take.

    def __init__(self, candidate, package):
        self.candidate = candidate
        self.package = package

    # Looking

    def find(self, name=None, role=None, contains=None):
        for node in self.nodes():
            if role not in (None, node.role):
                continue
            if name is not None and node.name == name or contains and contains in node.name:
                return node
        return None

    def see(self, name=None, role=None, contains=None, seconds=20):
        def seen():
            return f"{role or ''} {name or contains!r}. On the screen: {[n.name for n in self.nodes() if n.name]}"

        return wait(seen, lambda: self.reveal(name, role, contains), seconds * self.slow)

    def reveal(self, name, role, contains):
        """Where only what's visible is in the tree, a platform scrolls here."""
        return self.find(name, role, contains)

    def notes(self):
        return next((node for node in self.nodes() if node.role == "field"), None)

    def notes_are(self, wanted, seconds=20):
        def seen():
            node = self.notes()
            return f"the notes to be {wanted[:60]!r}, not {node and node.value[:60]!r}"

        return wait(seen, lambda: (n := self.notes()) and n.value == wanted and n, seconds * self.slow)

    def is_checked(self, name):
        return self.see(name, "radio").checked

    def chosen(self):
        return [node.name for node in self.nodes() if node.role == "radio" and node.checked]

    def is_above(self, first, second):
        return first.bounds[1] < second.bounds[1]

    def read_before(self, first, second):
        """Whether a screen reader comes to one before the other."""
        order = [(node.role, node.name) for node in self.nodes()]
        return order.index((first.role, first.name)) < order.index((second.role, second.name))

    # Doing

    def tap(self, name, role="button"):
        self.press(self.see(name, role))

    def choose(self, name):
        self.press(self.see(name, "radio"))
        wait(lambda: f"{name} to be chosen, not {self.chosen()}", lambda: self.is_checked(name))

    def tab_to(self, wanted, limit=20):
        """Only the keyboard gets there. Returns the names it came by."""
        came_by = []
        for _ in range(limit):
            focused = next((node for node in self.nodes() if node.focused and node.role != "other"), None)
            if focused and wanted(focused):
                return came_by
            came_by.append(focused.name if focused else None)
            self.key("tab")
            time.sleep(0.1)
        raise Failure(f"Tab never got there, only to {came_by}")

    def write(self, text):
        """Puts the focus in the notes by pointer, at their end, and types."""
        self.press(self.see_notes())
        wait("the focus in the notes", lambda: (n := self.notes()) and n.focused, 10 * self.slow)
        self.key("end")
        self.type(text)

    def see_notes(self):
        return wait("the notes", self.notes, 20 * self.slow)

    # The store, from outside the app

    def stored(self, job="demo-17"):
        """The draft in a copy of the candidate's own SQLite file: (answers' text, version)."""
        with tempfile.TemporaryDirectory() as folder:
            copy = self.copy_store(folder)
            database = sqlite3.connect(copy)
            try:
                assert database.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                return database.execute("SELECT answers, version FROM draft WHERE job_id = ?", [job]).fetchone()
            finally:
                database.close()

    def copy_store(self, folder):
        for name in ["drafts.sqlite3", "drafts.sqlite3-wal"]:
            raw = self.pull(f"fieldroom/{name}")
            if raw is not None:
                (Path(folder) / name).write_bytes(raw)
        return Path(folder) / "drafts.sqlite3"


class Desktop(Device):
    """The package is a folder, and `home` is where this app, and only it, keeps its data."""

    home = None

    def digest(self):
        whole = hashlib.sha256()
        for file in sorted(self.package.rglob("*")):
            if file.is_file():
                whole.update(str(file.relative_to(self.package)).encode() + file.read_bytes())
        return whole.hexdigest()

    def contains(self, text):
        return any(text.encode() in file.read_bytes() for file in self.package.rglob("*") if file.is_file())

    def installed_size(self):
        return sum(file.stat().st_size for file in self.package.rglob("*") if file.is_file())

    def folder(self):
        return next(self.home.rglob("drafts.sqlite3")).parent.parent

    def pull(self, name):
        file = self.folder() / name
        return file.read_bytes() if file.exists() else None

    def push(self, name, raw):
        (self.folder() / name).write_bytes(raw)

    @contextmanager
    def lock(self):
        """Another process holds SQLite's write lock, which is a real reason for a save to wait or fail."""
        store = self.folder() / "fieldroom" / "drafts.sqlite3"
        database = sqlite3.connect(store, isolation_level=None, check_same_thread=False)
        database.execute("BEGIN IMMEDIATE")
        held = Lock(database.close)  # Which rolls back.
        try:
            yield held
        finally:
            held.release()
