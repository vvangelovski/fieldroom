#!/usr/bin/env python3
"""
Runs the scenarios and the measurements on an installed app, and writes what happened as JSON.

    python3 tests/installed.py <linux|macos|android> <a|b|c> <the package> <results' folder> [R01 R02 … measure]

Every scenario starts from an app without data. The package is the app's folder on Linux, the .app
on macOS and the .apk on Android. It erases the data of the experiment's own apps, and nothing else.
"""

import json
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "server")]
import measure  # noqa: E402
import scenarios  # noqa: E402
import server  # noqa: E402


def open_device(platform, candidate, package):
    if platform == "linux":
        from device_linux import Linux as Platform
    elif platform == "macos":
        from device_macos import MacOS as Platform
    else:
        from device_android import Android as Platform
    return Platform(candidate, package)


def main(platform, candidate, package, folder, *only):
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    state = server.start()
    app = open_device(platform, candidate, package)
    results = {}
    for name, scenario in scenarios.ALL.items():
        if only and name not in only:
            continue
        started = time.monotonic()

        def picture(title, name=name):
            app.picture(out / f"{candidate}-{name}-{title}.png")

        try:
            entry = {"result": "pass", "observed": scenario(app, state, picture)}
        except scenarios.Untested as reason:
            entry = {"result": "untested", "why": str(reason)}
        except scenarios.Gap as reason:
            entry = {"result": "gap", "why": str(reason)}
        except Exception as error:  # noqa: BLE001
            entry = {"result": "fail", "why": f"{type(error).__name__}: {error}"}
            traceback.print_exc()
            try:
                if hasattr(app, "diagnose"):
                    print(app.diagnose())
                picture("failed")
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        state.release()
        state.down = False
        entry["seconds"] = round(time.monotonic() - started, 1)
        results[name] = entry
        print(f"{candidate} {name} {entry['result']}: {entry.get('observed') or entry.get('why')}", flush=True)
    measured = None
    if not only or "measure" in only:
        measured = measure.run(app, state)
        print(f"{candidate} measured: {json.dumps(measured['summary'])}", flush=True)
    app.kill()
    whole = {"platform": platform, "candidate": candidate, "scenarios": results, "measured": measured,
             "tree": getattr(app, "tree", None)}
    (out / f"{platform}-{candidate}.json").write_text(json.dumps(whole, indent=1, ensure_ascii=False) + "\n")
    return any(entry["result"] == "fail" for entry in results.values())


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
