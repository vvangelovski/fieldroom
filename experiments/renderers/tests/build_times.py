#!/usr/bin/env python3
"""
How long the three candidates take to build as a release, all on one machine and in turn.

    python3 tests/build_times.py <linux|macos|android> <results' .json> [a b c]

The first build downloads what it needs and is told apart. Then come three clean builds with all
downloads kept, five after a change of one label on the screen, and three after a change in the
core. It edits this checkout and puts it back, so commit first.
"""

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABEL = "Check answers"
SCREEN = {"a": "nsh/src/Inspection.tsx", "b": "flutter/ui/lib/src/inspection.dart", "c": "flutter/ui/lib/src/inspection.dart"}
CORE = {"a": "../../crates/fieldroom-core/src/drafts.rs", "b": "../../crates/fieldroom-core/src/drafts.rs",
        "c": "dart_core/lib/src/drafts.dart"}
CARGO_TARGET = ROOT / "nsh/target"


def build(candidate, target):
    started = time.monotonic()
    result = subprocess.run(  # noqa: S603
        [ROOT / "build.sh", candidate, target, "timed"], capture_output=True, text=True, check=False,
        env=os.environ | {"CARGO_TARGET_DIR": str(CARGO_TARGET)} if candidate == "a" else None)
    if result.returncode:
        raise SystemExit(result.stderr[-4000:])
    return round(time.monotonic() - started, 1)


def clean(candidate):
    made = [CARGO_TARGET, ROOT / "nsh/.nsh"] if candidate == "a" else [ROOT / "bridge/rust/target"]
    for folder in made:
        shutil.rmtree(folder, ignore_errors=True)
    if candidate != "a":
        subprocess.run(["flutter", "clean"], cwd=ROOT / f"flutter/app_{candidate}", check=True, capture_output=True)  # noqa: S603, S607


def changed(candidate, target, name, change, times):
    """Builds after each of some changes to one file, which gets its text back."""
    file = ROOT / name
    before = file.read_text()
    try:
        taken = []
        for number in range(times):
            file.write_text(change(before, number))
            taken.append(build(candidate, target))
        return taken
    finally:
        file.write_text(before)


def main(target, results, *only):
    whole = {"machine": platform.platform(), "processors": os.cpu_count(), "target": target, "seconds": {}}
    for candidate in only or ("a", "b", "c"):
        clean(candidate)
        taken = {"first, with downloads": [build(candidate, target)], "clean": []}
        for _ in range(3):
            clean(candidate)
            taken["clean"].append(build(candidate, target))
        assert LABEL in (ROOT / SCREEN[candidate]).read_text()
        taken["a label changed"] = changed(
            candidate, target, SCREEN[candidate], lambda text, n: text.replace(LABEL, f"{LABEL} {n}"), 5)
        taken["the core changed"] = changed(
            candidate, target, CORE[candidate], lambda text, n: f"{text}\n// {n}\n", 3)
        whole["seconds"][candidate] = taken
        print(candidate, json.dumps(taken), flush=True)
        Path(results).write_text(json.dumps(whole, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
