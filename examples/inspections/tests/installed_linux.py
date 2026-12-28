#!/usr/bin/env python3
"""
Milestone 0's exit test for a packaged app on Linux: it uses the app as a person with a keyboard
and a screen reader would, kills it, and looks at what's left.

    nsh package examples/inspections --target linux
    dbus-run-session -- xvfb-run python3 tests/installed_linux.py <the app's executable> [folder]

It reads the app through AT-SPI, what Orca uses, and types with xdotool. Both come from the
system's packages: python3-gi, gir1.2-atspi-2.0, at-spi2-core and xdotool. Pictures go to the
folder, if there is one.
"""

import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

NOTES = "Replace belt"


def wait(what, look, seconds=20):
    """What ``look`` returns, as soon as that's something."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if found := look():
                return found
        except GLib.Error:
            pass  # What we looked at has gone meanwhile.
        time.sleep(0.05)
    raise AssertionError(f"waited {seconds} s for {what}")


def everything(node):
    yield node
    for index in range(node.get_child_count()):
        child = node.get_child_at_index(index)
        if child:
            yield from everything(child)


class App:
    def __init__(self, executable, data):
        environment = os.environ | {"XDG_DATA_HOME": str(data), "GTK_A11Y": "atspi"}
        # GTK would use the person's own screen otherwise.
        environment.pop("WAYLAND_DISPLAY", None)
        self.process = subprocess.Popen([executable], env=environment)  # noqa: S603
        self.root = wait("the app in the accessibility tree", self.find_root)

    def find_root(self):
        desktop = Atspi.get_desktop(0)
        for index in range(desktop.get_child_count()):
            app = desktop.get_child_at_index(index)
            if app and app.get_process_id() == self.process.pid and app.get_child_count():
                return app
        return None

    def named(self, name, role=None):
        def look():
            for node in everything(self.root):
                if node.get_name() == name and role in (None, node.get_role_name()):
                    return node
            return None

        return wait(f"{role or 'something'} called {name!r}", look)

    def says(self, text):
        return self.named(text)

    def focused(self):
        for node in everything(self.root):
            if node.get_state_set().contains(Atspi.StateType.FOCUSED) and node.get_name():
                return node.get_name()
        return None

    def key(self, *keys):
        subprocess.run(["xdotool", "key", "--clearmodifiers", *keys], check=True)  # noqa: S603, S607

    def tab_to(self, name):
        """Only the keyboard gets there. Returns the names it came by."""
        came_by = []
        for _ in range(12):
            if self.focused() == name:
                return came_by
            before = self.focused()
            self.key("Tab")
            wait("the focus to move", lambda b=before: self.focused() not in (b, None))
            came_by.append(self.focused())
        raise AssertionError(f"Tab never got to {name!r}, only to {came_by}")

    def take_keyboard(self):
        """What a window manager does for the window in front. Xvfb has none."""
        command = ["xdotool", "search", "--onlyvisible", "--pid", str(self.process.pid)]

        def look():
            found = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
            return found.stdout.split()

        window = wait("the window", look)[-1]
        subprocess.run(["xdotool", "windowfocus", "--sync", window], check=True)  # noqa: S603, S607

    def kill(self):
        """SIGKILL: no handler of the app runs."""
        self.process.send_signal(signal.SIGKILL)
        self.process.wait()


def text_of(node):
    return Atspi.Text.get_text(node, 0, Atspi.Text.get_character_count(node))


def is_checked(node):
    return node.get_state_set().contains(Atspi.StateType.CHECKED)


def main(executable, pictures=None):
    def picture(name):
        if pictures:
            Path(pictures).mkdir(parents=True, exist_ok=True)
            path = str(Path(pictures) / f"{name}.png")
            subprocess.run(["import", "-window", "root", path], check=True)  # noqa: S603, S607

    with tempfile.TemporaryDirectory() as data:
        app = App(executable, data)
        try:
            app.says("Not started")
            for node in everything(app.root):
                if node.get_name():
                    print(f"  {node.get_role_name()}: {node.get_name()}")
            picture("1-first-start")

            app.take_keyboard()
            # A group of choices is one stop. The arrows go through it, and choose.
            app.tab_to("Pass")
            app.key("Down")
            wait("the next choice", lambda: is_checked(app.named("Needs repair", "radio button")))
            app.says("Saved on device")
            app.tab_to("Notes")
            subprocess.run(["xdotool", "type", "--delay", "30", NOTES], check=True)  # noqa: S603, S607
            wait("the notes", lambda: text_of(app.named("Notes", "text")) == NOTES)
            app.says("Saved on device")
            picture("2-saved")
        finally:
            app.kill()
        first = app.process.pid
        print(f"ok: filled in with the keyboard only, then killed process {first}")

        app = App(executable, data)
        try:
            app.says("Saved on device")
            assert app.process.pid != first
            assert text_of(app.named("Notes", "text")) == NOTES
            assert is_checked(app.named("Needs repair", "radio button"))
            assert not is_checked(app.named("Pass", "radio button"))
            picture("3-after-kill")
            print(f"ok: process {app.process.pid} shows the same draft")

            app.take_keyboard()
            for button, observers in [
                ("Close inspection", 0),
                ("Open inspection", 1),
                ("Close inspection", 0),
            ]:
                app.tab_to(button)
                app.key("space")
                app.tab_to("Check observers")
                app.key("space")
                app.says(f"Process {app.process.pid}, observers: {observers}")
            print("ok: a closed inspection leaves no observer")
        finally:
            app.kill()

        # Another process has the store for longer than the app waits for it.
        store = next(Path(data).rglob("drafts.sqlite3"))
        holder = sqlite3.connect(store, isolation_level=None)
        holder.execute("BEGIN IMMEDIATE")
        app = App(executable, data)
        try:
            retry = app.named("Try again")
            app.take_keyboard()
            assert not app.named("Notes", "text").get_state_set().contains(Atspi.StateType.SENSITIVE)
            subprocess.run(["xdotool", "type", "Hurry"], check=True)  # noqa: S603, S607
            assert NOTES not in text_of(app.named("Notes", "text"))
            picture("4-locked")
            holder.execute("ROLLBACK")
            app.tab_to(retry.get_name())
            app.key("space")
            app.says("Saved on device")
            assert text_of(app.named("Notes", "text")) == NOTES
            app.tab_to("Notes")
            app.key("ctrl+End")
            subprocess.run(["xdotool", "type", "--delay", "30", " now"], check=True)  # noqa: S603, S607
            wait("the notes", lambda: text_of(app.named("Notes", "text")) == f"{NOTES} now")
            app.says("Saved on device")
            print("ok: a store that was locked at the start works again in the same process, and nothing could be typed before")
        finally:
            holder.close()
            app.kill()

        app = App(executable, data)
        try:
            app.says("Saved on device")
            assert text_of(app.named("Notes", "text")) == f"{NOTES} now"
        finally:
            app.kill()


if __name__ == "__main__":
    main(*sys.argv[1:])
