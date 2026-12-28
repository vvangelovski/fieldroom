#!/usr/bin/env python3
"""
Milestone 0's exit test for the installed app on an Android device or emulator: it uses the app as
a person with a keyboard and a screen reader would, kills it, and looks at what's left.

    nsh package examples/inspections --target android
    python3 tests/installed_android.py <the .apk> [folder]

It needs `adb` and one connected device, reads the app through its accessibility nodes, what
TalkBack gets, and only presses keys. The app's data on that device is erased first. Pictures go
to the folder, if there is one.
"""

import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

APP = "org.fieldroom.inspections"
NOTES = "Replace belt"
CONTROLS = {"android.widget.Button", "android.widget.RadioButton"}


def adb(*command, check=True):
    result = subprocess.run(["adb", *command], capture_output=True, check=False)  # noqa: S603, S607
    if check and result.returncode:
        raise RuntimeError(f"adb {' '.join(command)}: {result.stderr.decode()}")
    return result.stdout.decode(errors="replace")


def shell(*command, check=True):
    return adb("shell", *command, check=check)


def nodes():
    """What's on the screen, as a screen reader is told."""
    shell("rm", "-f", "/sdcard/window.xml")
    shell("uiautomator", "dump", "/sdcard/window.xml", check=False)
    text = shell("cat", "/sdcard/window.xml", check=False)
    try:
        found = ET.fromstring(text)  # noqa: S314
    except ET.ParseError:
        return []  # The screen didn't rest. Look again.
    return [
        node.attrib | {"name": spoken(node)} for node in found.iter("node") if node.get("package") == APP
    ]


def spoken(node):
    """TalkBack names a control without a text of its own after the texts in it."""
    own = node.get("content-desc") or node.get("text")
    inside = (spoken(child) for child in node if child.get("focusable") != "true")
    return own or (" ".join(filter(None, inside)) if node.get("class") in CONTROLS else "")


def name(node):
    return node["name"]


def wait(what, look, seconds=60):
    """What ``look`` finds in the nodes, as soon as that's something."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := look(nodes()):
            return found
        time.sleep(0.2)
    seen = [name(node) for node in nodes() if name(node)]
    raise AssertionError(f"waited {seconds} s for {what}. On the screen: {seen}")


def named(wanted):
    return wait(repr(wanted), lambda found: next((n for n in found if wanted == name(n)), None))


def notes(found):
    return next((n for n in found if n["class"] == "android.widget.EditText"), None)


def is_notes(wanted):
    def look(found):
        node = notes(found)
        return node if node and node["text"] == wanted else None

    return wait(f"the notes to be {wanted!r}", look)


def key(code):
    shell("input", "keyevent", code)


def has_focus(wanted):
    def look(found):
        # What was typed is its text now, and no longer its name.
        if wanted == "Notes":
            return bool((node := notes(found)) and node["focused"] == "true")
        return any(n["focused"] == "true" and name(n) == wanted for n in found)

    return look


def is_checked(found, wanted):
    return any(n["class"] == "android.widget.RadioButton" and name(n) == wanted and n["checked"] == "true" for n in found)


def software_keyboard():
    return "mInputShown=true" in shell("dumpsys", "input_method")


def tab_to(wanted):
    """Only the keyboard gets there."""
    came_by = []
    for _ in range(12):
        found = wait("the screen", lambda found: found)
        if has_focus(wanted)(found):
            return
        came_by.append([name(n) or n["class"] for n in found if n["focused"] == "true"])
        key("KEYCODE_TAB")
    raise AssertionError(f"Tab never got to {wanted!r}, only to {came_by}")


def process():
    return shell("pidof", APP, check=False).strip()


def start():
    # Without system keys: the emulator on Apple silicon has none, and monkey gives up over that.
    shell("monkey", "--pct-syskeys", "0", "-p", APP, "-c", "android.intent.category.LAUNCHER", "1")
    return wait("the process", lambda _: process())


def kill():
    """The system ends the process at once, as when it's short of memory. The app isn't asked."""
    shell("am", "force-stop", APP)
    wait_gone = time.monotonic() + 10
    while process():
        assert time.monotonic() < wait_gone, "the process is still there"
        time.sleep(0.1)


def main(package, pictures=None):
    def picture(title):
        if pictures:
            Path(pictures).mkdir(parents=True, exist_ok=True)
            png = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, check=True)  # noqa: S607
            (Path(pictures) / f"{title}.png").write_bytes(png.stdout)

    adb("uninstall", APP, check=False)
    adb("install", package)

    first = start()
    named("Not started")
    for node in nodes():
        if name(node) or node["class"] == "android.widget.EditText":
            print(f"  {node['class']}: {name(node)!r}")
    field = notes(nodes())
    assert name(field) == "Notes", f"the field itself has no name, only {field}"
    picture("1-first-start")

    # A group of choices is one stop. The arrows go through it, and choose.
    tab_to("Pass")
    key("KEYCODE_DPAD_DOWN")
    wait("the next choice", lambda found: is_checked(found, "Needs repair"))
    named("Saved on device")
    tab_to("Notes")
    shell("input", "text", NOTES.replace(" ", "%s"))
    is_notes(NOTES)
    named("Saved on device")
    picture("2-saved")
    kill()
    print(f"ok: filled in with the keyboard only, then killed process {first}")

    second = start()
    named("Saved on device")
    assert second != first
    is_notes(NOTES)
    assert is_checked(nodes(), "Needs repair")
    assert not is_checked(nodes(), "Pass")
    picture("3-after-kill")
    print(f"ok: process {second} shows the same draft")

    left, top, right, bottom = map(int, re.findall(r"\d+", notes(nodes())["bounds"]))
    shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))
    wait("the software keyboard", lambda _: software_keyboard())
    is_notes(NOTES)
    picture("4-software-keyboard")
    key("KEYCODE_BACK")
    wait("the software keyboard to go", lambda _: not software_keyboard())
    print("ok: a finger in the notes brings the software keyboard")

    for button, observers in [
        ("Close inspection", 0),
        ("Open inspection", 1),
        ("Close inspection", 0),
    ]:
        tab_to(button)
        key("KEYCODE_SPACE")
        tab_to("Check observers")
        key("KEYCODE_SPACE")
        named(f"Process {second}, observers: {observers}")
    print("ok: a closed inspection leaves no observer")
    kill()


if __name__ == "__main__":
    main(*sys.argv[1:])
