#!/usr/bin/env python3
"""
Runs the experiment's own drivers as a program of its own, which the local workflow starts and can end.

    drive.py scenarios <platform> <a|b|c> <package> <results' folder> <scenario>...
    drive.py trial <platform> <a|b|c> <package> <result.json> <launches> <seconds of idling>

The scenarios are those of experiments/renderers/tests, unchanged. Only pictures on macOS are different: they're of the
app's window, because a person's Mac has other windows too.
"""

import json
import os
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path

EXPERIMENT = Path(__file__).resolve().parent.parent.parent / "experiments/renderers"
sys.path[:0] = [str(EXPERIMENT / "tests"), str(EXPERIMENT / "server")]
import installed  # noqa: E402


def macos(*question):
    said = subprocess.run([os.environ["FIELDROOM_MACOS"], *map(str, question)], capture_output=True, text=True, check=True)
    return json.loads(said.stdout)


def window_only():
    from device_macos import MacOS

    def picture(self, path):
        try:
            number = macos("window", self.pid())["window"]
            subprocess.run(["screencapture", "-x", "-o", f"-l{number}", str(path)], check=True, capture_output=True)
        except (subprocess.CalledProcessError, OSError) as error:
            print(f"no picture {Path(path).name}: {error}", flush=True)

    MacOS.picture = picture


# What an app's process uses. Each answers in bytes and nanoseconds.


def cpu_from_stat(text):
    after_name = text.rsplit(")", 1)[1].split()
    return (int(after_name[11]) + int(after_name[12])) * 10_000_000  # Ticks of 10 ms, on Linux and Android.


def usage(app):
    """Processor time so far, and the most memory it ever had."""
    if app.platform == "macos":
        said = macos("process", app.pid())
        return said["cpu_ns"], said["peak"]
    if app.platform == "linux":
        read = lambda name: Path(f"/proc/{app.pid()}/{name}").read_text()  # noqa: E731
    else:
        from device_android import shell
        read = lambda name: shell("cat", f"/proc/{app.pid()}/{name}")  # noqa: E731
    return cpu_from_stat(read("stat")), int(re.search(r"VmHWM:\s+(\d+)", read("status")).group(1)) * 1024


def resume(app):
    """From the home screen back to the running app, in ms, as Android measures it. None elsewhere."""
    if app.platform != "android":
        return None
    from device_android import shell
    before = app.pid()
    shell("input", "keyevent", "KEYCODE_HOME")
    time.sleep(2)
    said = shell("am", "start-activity", "-W", "-n", app.activity)
    if app.pid() != before or "LaunchState: HOT" not in said:
        raise AssertionError(f"this wasn't a resume: {said}")
    return int(re.search(r"TotalTime: (\d+)", said).group(1))


def trial(target, candidate, package, out, launches, idle):
    from scenarios import begin, fill
    state = installed.server.start()
    app = installed.open_device(target, candidate, package)
    raw = {"candidate": candidate, "platform": target, "at": time.time(), "memory_metric": app.memory_metric,
           "peak_metric": "lifetime maximum of the physical footprint" if target == "macos" else "VmHWM, resident with shared pages"}
    try:
        # Not measured: a fresh install, and a draft for the launches to restore.
        begin(app, state)
        fill(app)
        raw["launch_ms"] = []
        for _ in range(int(launches)):
            app.kill()
            time.sleep(1)
            with state.lock:
                state.log.clear()
            started = time.monotonic()
            app.start()
            ready = state.wait(lambda entry: entry.get("name") == "ready")
            if ready is None:
                raise AssertionError("the app never said that it was ready")
            raw["launch_ms"].append((ready["at"] - started) * 1000)
        time.sleep(5)
        raw["memory_idle"] = app.memory()
        before, started = usage(app)[0], time.monotonic()
        time.sleep(float(idle))
        raw["idle_cpu_percent"] = (usage(app)[0] - before) / 1e7 / (time.monotonic() - started)
        raw["resume_ms"] = resume(app)
        app.tap("Test tools")
        app.tap("Time 100 saves")
        saves = state.wait(lambda entry: entry.get("name") == "saves", 300)
        if saves is None:
            raise AssertionError("the saves never ended")
        raw["saves"] = saves["data"]
        app.tap("Open and close 100 times")
        if state.wait(lambda entry: entry.get("name") == "cycles", 300) is None:
            raise AssertionError("the cycles never ended")
        raw["memory_peak"] = usage(app)[1]
        raw["result"] = "pass"
    except Exception as error:  # noqa: BLE001
        traceback.print_exc()
        raw |= {"result": "fail", "why": f"{type(error).__name__}: {error}"}
    finally:
        app.kill()
        Path(out).write_text(json.dumps(raw, indent=1) + "\n")
    return raw["result"] != "pass"


def main(what, target, *rest):
    if target == "macos":
        window_only()
    return trial(target, *rest) if what == "trial" else installed.main(target, *rest)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
