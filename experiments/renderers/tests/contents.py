#!/usr/bin/env python3
"""
What's in a package: its files' sizes, and whether something of ours made with Rust is among them.

    python3 tests/contents.py <.apk, .tar, .tar.gz or folder>…
"""

import hashlib
import sys
import tarfile
import zipfile
from pathlib import Path

# What our own Rust leaves in a binary. Flutter's engine has some Rust of its own.
OURS = [b"fieldroom_core", b"renderer_bridge", b"rusqlite", b"flutter_rust_bridge"]


def files(package):
    if package.is_dir():
        for file in sorted(package.rglob("*")):
            if file.is_file() and not file.is_symlink():
                yield str(file.relative_to(package)), file.read_bytes()
    elif package.suffix == ".apk":
        with zipfile.ZipFile(package) as archive:
            for name in archive.namelist():
                yield name, archive.read(name)
    else:
        with tarfile.open(package) as archive:
            for member in archive:
                if member.isfile():
                    yield member.name, archive.extractfile(member).read()


def main(*packages):
    for package in map(Path, packages):
        found = list(files(package))
        digest = "" if package.is_dir() else f", SHA-256 {hashlib.sha256(package.read_bytes()).hexdigest()}"
        size = f", {package.stat().st_size:,} bytes as a file" if package.is_file() else ""
        print(f"{package.name}: {len(found)} files, {sum(len(raw) for _, raw in found):,} bytes{size}{digest}")
        for name, raw in sorted(found, key=lambda entry: -len(entry[1]))[:14]:
            print(f"  {len(raw):>12,}  {name}")
        for word in OURS:
            print(f"  {word.decode()}: {[name for name, raw in found if word in raw] or 'nowhere'}")
        print(f"  Rust's standard library: {[name for name, raw in found if b'/rustc/' in raw] or 'nowhere'}")


if __name__ == "__main__":
    main(*sys.argv[1:])
