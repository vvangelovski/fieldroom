"""
R01 to R13 of the brief, R04-long, the offline command on an installed app, and nothing about one platform or
candidate. A scenario returns what it observed. It raises Failure when something isn't as it must
be, and Untested when this platform's driver can't try it.
"""

import json
import random
import secrets
import time

from device import Failure, wait


class Untested(Exception):
    pass


class Gap(Exception):
    """The screen can do what ADR 0005 says it can't. Not a broken scenario, and not a pass."""


NOTES = "Replace belt"
SAVED = "Saved on device"
PENDING = "Draft, not saved yet"


def begin(app, server, fixture="A"):
    """A fresh install, and a server that has forgotten everything."""
    server.reset()
    server.serve(fixture)
    app.install()
    app.start()
    app.see("Not started")


def restart(app):
    app.kill()
    first = app.start()
    app.see_notes()
    return first


def fill(app, choice="Needs repair", text=NOTES):
    app.choose(choice)
    app.write(text)
    app.notes_are(text)
    app.see(SAVED)


def values(app, job="demo-17"):
    return json.loads(app.stored(job)[0])["values"]


def expect(what, found, wanted):
    if found != wanted:
        raise Failure(f"{what}: {found!r}, not {wanted!r}")


def r01(app, server, picture):
    begin(app, server)
    expect("chosen", app.chosen(), [])
    app.notes_are("")
    app.see("Form A, from the server")
    app.tap("Other job")
    app.see("Pump 2, boiler room")
    app.see("Not started")
    app.notes_are("")
    return "An empty form for both jobs"


def r02(app, server, picture):
    begin(app, server)
    fill(app)
    expect("stored", values(app), {"result": "repair", "notes": NOTES})
    picture("saved")
    first = app.pid()
    second = restart(app)
    app.see(SAVED)
    app.notes_are(NOTES)
    expect("chosen", app.chosen(), ["Needs repair"])
    picture("after-kill")
    if first == second:
        raise Failure("the same process")
    return f"Process {first} was killed, process {second} shows the same draft"


def r03(app, server, picture):
    begin(app, server)
    fill(app)
    with app.lock():
        app.write("!")
        app.see(PENDING)
        if app.find(SAVED):
            raise Failure("called saved while the disk was locked")
        app.kill()
    app.start()
    app.see(SAVED)
    held = app.see_notes().value
    if held not in (NOTES, NOTES + "!"):
        raise Failure(f"neither the older nor the newer text: {held!r}")
    seen = []
    chance = random.Random(17)  # noqa: S311
    text = held
    for _ in range(4):
        app.write(" ab cd ef")
        time.sleep(chance.random() * 0.4)
        said_saved = app.find(SAVED) is not None and (n := app.notes()) and n.value
        app.kill()
        json.loads(app.stored()[0])  # Checks the file's integrity too.
        app.start()
        app.see(SAVED)
        now = app.see_notes().value
        if not (text + " ab cd ef").startswith(now) or not now.startswith(text):
            raise Failure(f"{now!r} after {text!r}")
        if said_saved and len(now) < len(said_saved):
            raise Failure(f"said that {said_saved!r} was saved, and kept {now!r}")
        seen.append(len(now) - len(text))
        text = now
    return f"Killed with a save waiting: kept {held!r}. Killed at four other moments: kept {seen} of 9 characters more"


def r04(app, server, picture):
    begin(app, server)
    fill(app)
    app.kill()
    with app.lock() as held:
        app.start()
        held.release_after(3)  # The core waits for 5 s. R04-long is about more than that.
        app.see_notes()
        delayed = app.find("Loading") is not None
        app.press(app.see_notes())
        app.key("end")
        app.type("quick brown")
    app.see(SAVED)
    typed = app.see_notes().value
    if "quick brown" not in typed.replace(NOTES, "").lower():  # A Mac may start it with a capital.
        raise Failure(f"what was typed early is gone: {typed!r}")
    app.type(" fox jumps")
    app.see(SAVED)
    final = wait("all of the text", lambda: (n := app.notes()) and n.value.endswith("jumps") and n.value)
    app.see(SAVED)
    restart(app)
    app.notes_are(final)
    expect("chosen", app.chosen(), ["Needs repair"])
    return f"The first read was {'late' if delayed else 'not late'}. Kept {final!r} and the choice"


def r04_long(app, server, picture):
    """Not of the brief: the lock outlasts the store's patience while it's being opened."""
    begin(app, server)
    fill(app)
    app.kill()
    with app.lock():
        app.start()
        app.see_notes()
        time.sleep(7)
        app.write("!")
    time.sleep(1)
    said = wait("a save, or an offer to try again", lambda: app.find(SAVED) or app.find("Save again"), 30 * app.slow)
    again = said.name == "Save again"
    if again:
        app.press(said)
        time.sleep(2)
    if not app.find(SAVED):
        picture("stuck")
        raise Failure(f"“Save again” doesn't help once the lock is gone: {[n.name for n in app.nodes() if 'read' in n.name]}")
    return f"Saved {'after “Save again”' if again else 'by itself'} once the lock was gone"


def r05(app, server, picture):
    begin(app, server)

    def observers(wanted):
        app.tap("Check observers")
        app.see(contains=f"observers: {wanted}")

    observers(1)
    app.tap("Close inspection")
    observers(0)
    app.tap("Open inspection")
    app.see_notes()  # The buttons are elsewhere before that, and the next press would hit a choice.
    observers(1)
    app.tap("Test tools")
    observers(0)
    app.tap("Open and close 100 times")
    said = app.see(contains="Opened and closed", seconds=120).name
    observers(0)
    released = server.wait(lambda entry: entry.get("name") == "cycles")["data"]["release_us"]
    return f"{said}. The slowest was let go of after {max(released) / 1000:.1f} ms"


def r06(app, server, picture):
    begin(app, server)
    fill(app)
    app.tap("Other job")
    app.see("Not started")
    app.notes_are("")
    expect("chosen", app.chosen(), [])
    fill(app, "Pass", "Second job")
    for _ in range(3):
        app.tap("Other job")
        app.see("Conveyor 4, east hall")
        app.notes_are(NOTES)
        expect("chosen", app.chosen(), ["Needs repair"])
        app.tap("Other job")
        app.see("Pump 2, boiler room")
        app.notes_are("Second job")
        expect("chosen", app.chosen(), ["Pass"])
    expect("job 17", values(app), {"result": "repair", "notes": NOTES})
    expect("job 18", values(app, "demo-18"), {"result": "pass", "notes": "Second job"})
    return "Nothing crossed over in three rounds, on the screen or in the store"


def r07(app, server, picture):
    begin(app, server)
    fill(app)
    with app.lock():
        app.write(" now")
        said = app.see(contains="Not saved", seconds=40).name
        app.notes_are(NOTES + " now")
        picture("not-saved")
    if NOTES in said:
        raise Failure(f"the error repeats what was typed: {said!r}")
    app.tap("Save again")
    app.see(SAVED)
    restart(app)
    app.notes_are(NOTES + " now")
    return said


def r08(app, server, picture):
    """The decisive demonstration, then the fixtures that must not work."""
    begin(app, server)
    fill(app)
    label = f"Technician notes {secrets.token_hex(3)}"  # Nobody knew it when the app was built.
    if app.contains("Unable to access") or app.contains(label):
        raise Failure("form B is in the package already")
    if not app.contains("Check answers"):
        raise Failure("the search doesn't find what is in the package")
    before, build = app.digest(), app.see(contains="Build ").name
    process = app.pid()
    picture("form-A")

    server.serve("B", {"notes": label})
    app.tap("Reload form")
    app.see("Form B, from the server")
    asked = server.wait(lambda entry: entry.get("fixture") == "B")
    field = app.see_notes()
    expect("the notes' name", field.name, label)
    new = app.see("Unable to access", "radio")
    if not app.is_above(field, new):
        raise Failure("the order didn't change")
    app.notes_are(NOTES)
    expect("chosen", app.chosen(), ["Needs repair"])
    app.choose("Unable to access")
    app.see(SAVED)
    picture("form-B")
    expect("the process", app.pid(), process)

    server.down = True
    restart(app)
    app.see("Form B, from this device")
    app.see(SAVED)
    app.see(label)
    app.notes_are(NOTES)
    expect("chosen", app.chosen(), ["Unable to access"])
    expect("the package", (app.digest(), app.see(contains="Build ").name), (before, build))
    picture("form-B-offline")
    app.tap("Reload form")
    app.see(contains="Form B stays")
    server.down = False

    kept = {"result": "inaccessible", "notes": NOTES}
    server.serve("D")
    app.tap("Reload form")
    app.see(contains="“inaccessible” is no longer offered")
    expect("chosen", app.chosen(), [])
    app.tap("Check answers")
    app.see("Missing: Result")
    expect("stored under D", values(app), kept)

    server.serve("C")
    app.tap("Reload form")
    app.see(contains="can’t show “Customer signature”")
    for name in ["Check answers", "Queue"]:
        if (button := app.find(name, "button")) and button.enabled:
            raise Failure(f"{name} works although a required control is missing")
    app.write(".")
    app.see(SAVED)
    kept["notes"] += "."
    expect("stored under C", values(app), kept)
    picture("form-C")

    refused = {}
    for name in ["E-duplicate", "E-malformed", "E-oversized"]:
        server.serve(name)
        app.tap("Reload form")
        refused[name] = app.see(contains={
            "E-duplicate": "two fields", "E-malformed": "complete JSON", "E-oversized": "larger than"}[name]).name
        app.see(contains="can’t show “Customer signature”")  # Form C is still all there.
    server.serve("B")
    app.tap("Reload form")
    app.see("Form B, from the server")
    app.see("Technician notes")

    server.serve("F")
    app.tap("Reload form")
    app.see("Form F, from the server")
    app.see("Start again with the new form")
    if app.find("Repaired", "radio"):
        raise Failure("old answers are shown with the new meaning")
    expect("stored under F", values(app), kept)
    app.kill()
    app.start()
    app.see(contains="Please review them")
    picture("form-F")
    app.tap("Start again with the new form")
    app.see("Repaired", "radio")
    app.see(SAVED)
    stored = json.loads(app.stored()[0])
    expect("the new draft", (stored["operation_version"], stored["values"]), (2, {}))
    expect("the old answers", stored["previous"], {"operation_version": 1, "values": kept})
    return {
        "package_sha256": before, "build": build, "process": process, "label": label,
        "request": {key: asked[key] for key in ("path", "bytes", "sha256")}, "refused": refused,
    }


def r09(app, server, picture):
    begin(app, server)
    try:
        app.tab_to(lambda node: node.role == "radio")
    except Failure as error:
        if app.platform != "macos":
            raise
        return r09_unseen(app, server, picture, error)
    app.key("down")
    if not app.find("Needs repair", "radio").checked:  # The first arrow may choose the first one.
        app.key("down")
    wait("the choice", lambda: app.is_checked("Needs repair"))
    came_by = app.tab_to(lambda node: node.role == "field")
    if len(came_by) != 1:
        raise Failure(f"more than one stop between the choices and the notes: {came_by}")
    app.type(NOTES)
    app.notes_are(NOTES)
    app.see(SAVED)
    picture("keyboard-focus")
    came_by = app.tab_to(lambda node: node.name == "Close inspection")
    app.key("space")
    app.see("Open inspection", "button")
    return f"One stop for the choices, the arrows choose. From the notes to closing: {came_by}"


def r09_unseen(app, server, picture, error):
    """Flutter doesn't tell macOS where the focus is. So this looks at what the keys do, and at the picture."""
    begin(app, server)
    app.key("tab")
    app.key("down")
    time.sleep(0.5)
    if not app.find("Needs repair", "radio").checked:
        app.key("down")
    wait("the choice", lambda: app.is_checked("Needs repair"))
    app.key("tab")
    app.type(NOTES)
    app.notes_are(NOTES)
    app.see(SAVED)
    for _ in range(4):  # Check answers, Queue, Send queued, Close inspection
        app.key("tab")
        time.sleep(0.2)
    picture("keyboard-focus")
    app.key("space")
    app.see("Open inspection", "button")
    return f"One stop for the choices, the arrows choose, one Tab to the notes and four to closing. macOS isn't told where the focus is: {error}"


def r10(app, server, picture):
    if app.platform != "android":
        raise Untested("only on Android")
    begin(app, server)
    app.choose("Needs repair")
    return app.touch(NOTES, SAVED, picture)


def r11(app, server, picture):
    begin(app, server)
    fill(app)
    restart(app)
    app.notes_are(NOTES)
    tree = [f"{n.raw}: {n.name!r}{f' = {n.value!r}' if n.role == 'field' else ''}{' checked' if n.checked else ''}"
            for n in app.nodes() if n.name or n.role == "field"]
    app.tree = tree
    problems = []
    if (field := app.notes()).name != "Notes":
        problems.append(f"with text in it, the notes are called {field.name!r}")
    if not app.find("Result"):
        problems.append("the group of choices has no name")
    for name, role in [("Pass", "radio"), ("Needs repair", "radio"), (SAVED, None), ("Close inspection", "button")]:
        if not app.find(name, role):
            problems.append(f"no {role or 'text'} called {name!r}")
    if app.chosen() != ["Needs repair"]:
        problems.append(f"chosen: {app.chosen()}")
    with app.lock():
        app.write("!")
        error = app.see(contains="Not saved", seconds=40).name
    server.serve("B")
    app.tap("Reload form")
    new = app.see("Unable to access", "radio")
    if not app.read_before(app.see_notes(), new):
        problems.append("after the server moved the notes up, they're still read after the choices")
    if problems:
        raise Failure("; ".join(problems))
    around = "The field itself has no name, only the group around it. " if "by the group" in field.raw else ""
    return f"{around}Roles, names, the chosen value, the status and the error ({error!r}) are in the tree"


def r12(app, server, picture):
    begin(app, server)
    fill(app)
    app.push("sentinel.txt", b"reached")
    app.tap("Test tools")
    app.tap("Probe limits")
    said = app.see(contains="Screen reaches").name
    reached = server.wait(lambda entry: entry["path"] == "/sentinel", 1) is not None
    if reached or "allowed" in said:
        raise Gap(f"{said}. The server {'saw' if reached else 'did not see'} the request")
    return f"{said}. The server saw no request"


def r13(app, server, picture):
    begin(app, server)
    app.choose("Pass")
    app.press(app.see_notes())
    if not hasattr(app, "paste"):
        for typed in range(67, 1006, 67):  # `input text` loses a part of a long one.
            app.type("x" * 67)
            wait("the text", lambda typed=typed: (n := app.notes()) and len(n.value) >= min(typed, 1000), 20 * app.slow)
        app.see(SAVED)
        expect("length", len(values(app)["notes"]), 1000)
        return "Typed 1,005 ASCII characters, 1,000 were kept. This driver can't enter other characters"
    result = {}
    for name, text in {
        "1,005 Cyrillic letters": "ж" * 1005,
        "999 letters and 😀": "x" * 999 + "😀",
        "998 letters and 👩‍🔧 (3 code points)": "x" * 998 + "👩‍🔧",
        "1,005 times 😀": "😀" * 1005,
    }.items():
        app.kill()
        app.install()
        app.start()
        app.see("Not started")
        app.press(app.see_notes())
        app.paste(text)
        app.see(SAVED)
        time.sleep(0.5)
        kept = values(app)["notes"]
        result[name] = {"code points kept": len(kept), "a prefix": text.startswith(kept)}
        if len(kept) > 1000:
            raise Failure(f"{name}: {len(kept)} code points, more than Django takes")
    if hasattr(app, "compose"):
        begin(app, server)  # The field is full, and takes no more.
        app.press(app.see_notes())
        result["composing"] = app.compose()
        app.see(SAVED)
    return result


def offline(app, server, picture):
    """The offline command on an installed app. Its rules are tested in offline.py."""
    begin(app, server)
    fill(app)
    app.tap("Queue")
    app.see("Queued on device")
    restart(app)
    app.see("Queued on device")
    server.faults = ["lose_response"]
    app.tap("Send queued")
    app.see(contains="without an answer yet")
    expect("effects", server.ledger.effects, ["c-demo-17"])
    restart(app)
    app.see(contains="without an answer yet")
    app.tap("Send queued")
    app.see("Accepted by the server")
    expect("effects", server.ledger.effects, ["c-demo-17"])
    picture("accepted")
    return "Queued, restarted, sent, the answer was lost, restarted, sent again, accepted. One effect on the server"


ALL = {
    "R01": r01, "R02": r02, "R03": r03, "R04": r04, "R04-long": r04_long, "R05": r05, "R06": r06, "R07": r07, "R08": r08,
    "R09": r09, "R10": r10, "R11": r11, "R12": r12, "R13": r13, "offline": offline,
}
