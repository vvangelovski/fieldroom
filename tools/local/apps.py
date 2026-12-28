"""Uses the built apps as they'd be installed: a copy in a folder of its own, or an emulator of its own."""

import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import doctor as doctor_module
import targets
from emulator import Emulator, NoEmulator
from steps import BLOCKED, FAIL, LOCAL, PASS, ROOT, UNTESTED

HERE = Path(__file__).resolve().parent
EXAMPLE = ROOT / "examples/inspections/tests"
DISPLAY = ["dbus-run-session", "--", "xvfb-run", "-a", "-s", "-screen 0 1280x1024x24"]


def scenario_names():
    text = (targets.EXPERIMENT / "tests/scenarios.py").read_text()
    names = re.findall(r'"([\w-]+)": \w+', text.split("\nALL = {", 1)[1])
    return sorted(names, key=lambda name: name == "R10")  # It takes the emulator's keyboard away, so it's last.


def python(target):
    """On Linux the drivers want the system's Python, which has its accessibility library."""
    return [*DISPLAY, doctor_module.Doctor().need_system_python()] if target == "linux" else ["python3"]


class Ours:
    """
    On macOS an app keeps its data in the person's own Library. A folder that we didn't make is theirs, and stays. This
    list also knows ours after a run that was cut off.
    """

    def __init__(self, library=None, known=LOCAL / "app-data.json"):
        self.library = library or Path.home() / "Library/Application Support"
        self.known = known

    def _read(self):
        return json.loads(self.known.read_text()) if self.known.exists() else []

    def claim(self, identifier):
        """Why the app can't be used, or None."""
        ours = self._read()
        if identifier not in ours:
            if (self.library / identifier).exists():
                return f"~/Library/Application Support/{identifier} was there before: look at it, and move it away"
            self.known.parent.mkdir(parents=True, exist_ok=True)
            self.known.write_text(json.dumps([*ours, identifier]))
        return self.erase(identifier)

    def erase(self, identifier):
        if identifier in self._read():
            shutil.rmtree(self.library / identifier, ignore_errors=True)

    def release(self, identifier):
        self.erase(identifier)
        self.known.write_text(json.dumps([one for one in self._read() if one != identifier]))


def end_leftovers(folder):
    """A driver that was stopped leaves its app. Only what runs from this run's own copy is ended."""
    listed = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, check=True).stdout
    for line in listed.splitlines():
        pid, _, command = line.strip().partition(" ")
        if command.strip().startswith(f"{folder}/"):
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass


@contextmanager
def installed(run, artifact):
    """A copy of the app that is what was built, and nothing left of it afterwards. Gives its path, or None."""
    target, candidate = artifact["platform"], artifact["candidate"]
    name, source = f"install {candidate} for {target}", Path(artifact["path"])
    folder = LOCAL / "installed" / f"{run.folder.name}-{target}-{candidate}-{time.monotonic_ns()}"
    folder.mkdir(parents=True)
    ours = identifier = None
    try:
        package = folder / source.name
        shutil.copytree(source, package, symlinks=True) if source.is_dir() else shutil.copy2(source, package)
        if targets.digest(package) != artifact["digest"]:
            run.record(name, FAIL, "the copy isn't what was built")
            yield None
            return
        if target == "macos":
            said = plistlib.loads((package / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"]
            ours = Ours()
            if theirs := ours.claim(said):
                run.record(name, BLOCKED, theirs)
                yield None
                return
            identifier = said
        yield package
        if target == "macos" and targets.digest(package) != artifact["digest"]:
            run.record(name, FAIL, "the app changed while it was used")
    finally:
        end_leftovers(folder)
        if identifier:
            ours.release(identifier)
        shutil.rmtree(folder, ignore_errors=True)


def judge(run, name, results, wanted, artifact):
    """One line for what the scenarios said. Only what passed is called that."""
    try:
        found = json.loads(results.read_text())["scenarios"]
    except (OSError, ValueError, KeyError):
        return run.record(f"{name}: results", FAIL, "the driver left none")
    kinds = {}
    for scenario in wanted:
        kinds.setdefault(found.get(scenario, {}).get("result", "missing"), []).append(scenario)
    for scenario in kinds.get("untested", []):
        run.not_here(f"{name}, {scenario}", found[scenario]["why"], "No job covers it on this platform either")
    if gaps := kinds.get("gap"):
        run.note(f"{name}: {', '.join(gaps)} is a known gap, neither broken nor passed: {found[gaps[0]]['why']}")
    seen = found.get("R08", {}).get("observed")
    if seen and artifact["build_id"] not in seen["build"]:
        return run.record(f"{name}: results", FAIL, f"the screen says {seen['build']!r}, and {artifact['build_id']} was built")
    text = "; ".join(f"{len(names)} {kind}" + ("" if kind == "pass" else f" ({', '.join(names)})") for kind, names in kinds.items())
    status = FAIL if {"fail", "missing"} & set(kinds) else PASS if "pass" in kinds else UNTESTED
    return run.record(f"{name}: results", status, text)


def _use(run, artifact, names, env, part=""):
    target, candidate = artifact["platform"], artifact["candidate"]
    name = f"use {candidate} on {target}{part}"
    with installed(run, artifact) as package:
        if package is None:
            return False
        out = run.folder / "results" / f"{target}-{candidate}{part.replace(' ', '-').replace(',', '')}"
        out.mkdir(parents=True)
        if candidate != "example":
            fine = run.step(name, [*python(target), HERE / "drive.py", "scenarios", target, candidate, package, out, *names],
                            env=env, timeout=3600)
            return judge(run, name, out / f"{target}-{candidate}.json", names, artifact) and fine
        command = {
            # Without pictures, which would be of the whole screen.
            "macos": ["swift", EXAMPLE / "installed_macos.swift", package],
            "android": ["python3", EXAMPLE / "installed_android.py", package, out],
        }.get(target)
        if target == "linux":
            command = [*python(target), EXAMPLE / "installed_linux.py", targets.main_binary(package, target), out]
        return run.step(name, command, env=env, timeout=1200)


def screens(run, candidate, target, env):
    """The screens' own tests, which NSH runs in an app that it builds for them."""
    folder = ROOT / "examples/inspections" if candidate == "example" else targets.EXPERIMENT / "nsh"
    command = ["nsh", "test", folder, "--target", target, *(["--headless"] if target == "linux" else [])]
    return run.step(f"screen tests of {candidate} on {target}", command,
                    env=env | {"CARGO_TARGET_DIR": str(ROOT / "target")}, timeout=3600)


def test(run, doctor, artifact, names=None):
    """Everything that an installed app has to pass."""
    target, candidate = artifact["platform"], artifact["candidate"]
    if missing := doctor.missing(target, candidate, installed=True):
        return run.record(f"use {candidate} on {target}", BLOCKED, "; ".join(missing))
    if busy := doctor_module.Doctor().need_port():
        return run.record(f"use {candidate} on {target}", BLOCKED, busy)
    env = targets.environment()
    if target == "macos":
        env["FIELDROOM_MACOS"] = str(doctor_module.compiled())
    if target != "android":
        fine = _use(run, artifact, names or scenario_names(), env)
        return (candidate not in ("example", "a") or names is not None or screens(run, candidate, target, env)) and fine
    names, fine = names or scenario_names(), True
    # Without its keyboard after R10, an emulator is of no use to the next one.
    parts = [("", [one for one in names if one != "R10"]), (", touch", [one for one in names if one == "R10"])]
    for part, some in parts if candidate != "example" else [("", names)]:
        if not some:
            continue
        try:
            with Emulator(run.folder / f"emulator-{candidate}.log") as emulator:
                if candidate == "example":
                    emulator.adb("shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "1")
                fine = _use(run, artifact, some, emulator.env, part) and fine
                if candidate == "example":
                    fine = screens(run, candidate, target, emulator.env) and fine
        except NoEmulator as error:
            fine = run.record(f"emulator for {candidate}{part}", BLOCKED, str(error))
    return fine
