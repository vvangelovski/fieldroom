#!/usr/bin/env python3
"""
Prints the results, and small versions of the pictures as base64 between two marks. For CI's log,
which anybody can read.

    python3 tests/show.py <results' folder>
"""

import base64
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

WANTED = ["failed", "R08-form-A", "R08-form-B", "R09-keyboard-focus", "R10-", "R07-", "R08-form-F"]


def small(picture, to):
    if shutil.which("sips"):
        command = ["sips", "-Z", "900", "-s", "format", "jpeg", "-s", "formatOptions", "50", picture, "--out", to]
    else:
        command = ["convert", picture, "-resize", "900x900>", "-quality", "50", to]
    return subprocess.run(command, capture_output=True, check=False).returncode == 0  # noqa: S603


def main(folder):
    for file in sorted(Path(folder).rglob("*.json")):
        print(f"=== {'-'.join(file.relative_to(folder).parts)}")
        print(file.read_text())
    with tempfile.TemporaryDirectory() as scratch:
        for picture in sorted(Path(folder).rglob("*.png")):
            to = Path(scratch) / f"{picture.stem}.jpg"
            if any(part in picture.name for part in WANTED) and small(picture, to):
                print(f"--- picture {to.name}")
                print("\n".join(textwrap.wrap(base64.b64encode(to.read_bytes()).decode(), 4000)))
                print("--- end")


if __name__ == "__main__":
    main(sys.argv[1])
