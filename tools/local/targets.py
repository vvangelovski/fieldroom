"""The apps that can be built here, what each is made from, and what was built."""

import hashlib
import json
import os
import platform
import re
import shutil
import tarfile
import time
import zipfile
from pathlib import Path

from steps import BLOCKED, FAIL, LOCAL, ROOT, UNSUPPORTED, git, revision

EXPERIMENT = ROOT / "experiments/renderers"
HOST = {"Linux": "linux", "Darwin": "macos"}.get(platform.system(), platform.system().lower())
ARCH = {"aarch64": "arm64", "amd64": "x86_64"}.get(platform.machine().lower(), platform.machine().lower())
PLATFORMS = ("linux", "macos", "android")
MAINTAINED = ("example", "a")
ARCHIVED = ("b", "c")  # Built only with --archived. See experiments/renderers/archive/README.md.
COMPARED = ("a", *ARCHIVED)
ARCHIVE = "experiments/renderers/archive"

_FLUTTER = ["crates", "experiments/renderers/rust", "experiments/renderers/dart_core", "experiments/renderers/bridge",
            "experiments/renderers/flutter/api", "experiments/renderers/flutter/ui", "experiments/renderers/build.sh",
            "experiments/renderers/install-flutter.sh"]
# The files that each app is made from. As in the keys of the caches in renderers.yml, but for each app.
INPUTS = {
    "example": ["Cargo.toml", "Cargo.lock", "crates", "examples/inspections", "scripts/install-nsh.sh"],
    "a": ["Cargo.toml", "Cargo.lock", "crates", "scripts/install-nsh.sh", "examples/inspections/src", "experiments/renderers/build.sh",
          "experiments/renderers/nsh", "experiments/renderers/rust"],
    "b": [*_FLUTTER, "experiments/renderers/flutter/app_b"],
    "c": [*_FLUTTER[2:3], *_FLUTTER[4:], "experiments/renderers/flutter/app_c"],
}
NAMES = {"example": "the inspections example", "a": "A, NSH and Rust", "b": "B, Flutter and Rust", "c": "C, Flutter and Dart"}

JOBS = {  # Who checks an app on a platform that this machine doesn't have.
    ("example", "linux"): "CI job `linux`", ("example", "macos"): "CI job `macos`", ("example", "android"): "CI job `android`",
    ("a", "linux"): "No CI job packages it", ("a", "macos"): "Job `macos` of renderers.yml", ("a", "android"): "renderers-android.yml",
}


def job(candidate, target):
    return JOBS.get((candidate, target), "It's archived, and no CI job builds it")


def pin(script):
    return re.search(r"^version=(\S+)", (ROOT / script).read_text(), re.MULTILINE).group(1)


def unsupported(target):
    """Why this machine can never build and run apps for a platform, or None."""
    if target not in PLATFORMS:
        return f"there's no platform {target!r}, only {', '.join(PLATFORMS)}"
    if (HOST, ARCH) not in (("linux", "x86_64"), ("macos", "arm64")):
        return f"no tools are pinned for {HOST} on {ARCH}"
    if target != "android" and target != HOST:
        return f"it needs {target}, and this is {HOST}"
    return None


def environment():
    """Ours, with the pinned tools first if `make tools` put them here."""
    known = os.environ.copy()
    folders = [ROOT / ".nsh-dist/nsh/bin", LOCAL / "flutter/bin"]
    if sdk := android_sdk():
        known["ANDROID_HOME"] = str(sdk)
        folders.append(sdk / "platform-tools")
    if (LOCAL / "jdk").is_dir():
        # Somebody's JAVA_HOME may be an older Java that their other projects need.
        known["JAVA_HOME"] = str((LOCAL / "jdk").resolve())
        folders.append(LOCAL / "jdk/bin")
    known["PATH"] = os.pathsep.join([*(str(folder) for folder in folders if folder.is_dir()), known.get("PATH", "")])
    known.setdefault("CARGO_INCREMENTAL", "0")  # As in CI.
    if HOST == "macos":
        # Flutter would build for Intel too, and NSH doesn't.
        known["FLUTTER_XCODE_ARCHS"] = ARCH
    return known


def android_sdk():
    places = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"), Path.home() / "Library/Android/sdk"]
    return next((Path(place) for place in places if place and Path(place).is_dir()), None)


def fingerprint(paths, root=ROOT):
    """Of the files that git knows or would take, with changes that aren't committed."""
    whole = hashlib.sha256()
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *paths, root=root)
    for name in sorted(set(filter(None, names.split("\0")))):
        file = Path(root) / name
        whole.update(f"{name}\0".encode())
        if file.is_file():
            whole.update(hashlib.sha256(file.read_bytes()).digest())
    return whole.hexdigest()


def digest(package):
    """Of an app, whether it's one file or a folder."""
    whole = hashlib.sha256()
    for file in [package] if package.is_file() else sorted(package.rglob("*")):
        name = file.relative_to(package) if file != package else ""
        if file.is_symlink():
            whole.update(f"{name}\0{os.readlink(file)}\0".encode())
        elif file.is_file():
            whole.update(f"{name}\0".encode() + hashlib.sha256(file.read_bytes()).digest())
    return whole.hexdigest()


def size(package):
    files = [package] if package.is_file() else package.rglob("*")
    return sum(file.stat().st_size for file in files if file.is_file() and not file.is_symlink())


def main_binary(package, target):
    if target == "macos":
        import plistlib
        name = plistlib.loads((package / "Contents/Info.plist").read_bytes())["CFBundleExecutable"]
        return package / "Contents/MacOS" / name
    return next(file for file in sorted(package.iterdir())
                if file.is_file() and os.access(file, os.X_OK) and ".so" not in file.name)


def architectures(package, target):
    import subprocess
    if target == "android":
        with zipfile.ZipFile(package) as whole:
            return sorted({name.split("/")[1] for name in whole.namelist() if name.startswith("lib/")})
    if target == "macos":
        command = ["lipo", "-archs", str(main_binary(package, target))]
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout.split()
    return [ARCH]


def folder_of(candidate, target):
    return LOCAL / "artifacts" / f"{target}-{candidate}"


def current(candidate, target):
    """What was built from the sources as they are now, or None. Never something older or changed."""
    try:
        made = json.loads((folder_of(candidate, target) / "artifact.json").read_text())
        package = folder_of(candidate, target) / made["package"]
        if made["sources"] == fingerprint(INPUTS[candidate]) and made["digest"] == digest(package):
            return made | {"path": str(package)}
    except (OSError, KeyError, ValueError):
        pass
    return None


def _built_example(target):
    out = ROOT / ".nsh/out"
    pattern = {"macos": "*.app", "android": "*.apk", "linux": "*.tar.gz"}[target]
    return sorted(out.rglob(pattern), key=lambda path: len(path.parts))[0]


def build(run, doctor, candidate, target):
    """Builds a release and keeps it with a note of what it is. The note, or None."""
    name = f"build {candidate} for {target}"
    if why := unsupported(target):
        run.record(name, UNSUPPORTED, f"{why}. {job(candidate, target)}")
        return None
    if missing := doctor.missing(target, candidate):
        run.record(name, BLOCKED, "; ".join(missing))
        return None
    sources = fingerprint(INPUTS[candidate])
    known = revision()
    identity = f"local-{known['commit'][:8]}-{sources[:8]}"
    environ = environment()
    if candidate in ("example", "a"):
        environ["CARGO_TARGET_DIR"] = str(ROOT / "target")
    else:
        environ.pop("CARGO_TARGET_DIR", None)
    said = run.folder / f"built-{target}-{candidate}.txt"
    if candidate == "example":
        shutil.rmtree(ROOT / ".nsh/out", ignore_errors=True)
        command = ["nsh", "package", "examples/inspections", "--target", target]
        command += ["--abi", {"arm64": "arm64-v8a"}.get(ARCH, ARCH)] if target == "android" else []
    else:
        command = [EXPERIMENT / "build.sh", candidate, target, identity]
        command += [{"x86_64": "x64"}.get(ARCH, ARCH)] if target == "android" else []
    started = time.time()
    if not run.step(name, command, env=environ, timeout=5400, output=said):
        return None
    folder = folder_of(candidate, target)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    try:
        made = _built_example(target) if candidate == "example" else Path(said.read_text().strip().splitlines()[-1])
        if made.is_file() and made.stat().st_mtime < started - 2:
            raise ValueError(f"{made.name} is older than this build")
        package = folder / {"macos": made.name, "android": f"{candidate}.apk", "linux": "app"}[target]
        if made.name.endswith(".tar.gz"):
            with tarfile.open(made) as archive:
                archive.extractall(package, filter="data")
            inside = list(package.iterdir())
            if len(inside) == 1 and inside[0].is_dir():
                package = inside[0]
        elif made.is_dir():
            shutil.copytree(made, package, symlinks=True)
        else:
            shutil.copy2(made, package)
        note = {
            "candidate": candidate, "platform": target, "architectures": architectures(package, target), "mode": "release",
            "build_id": None if candidate == "example" else identity, "revision": known, "sources": sources,
            "package": str(package.relative_to(folder)), "digest": digest(package), "installed_bytes": size(package),
            "executable_bytes": None if target == "android" else size(main_binary(package, target)),
        }
    except (OSError, IndexError, StopIteration, ValueError, tarfile.TarError) as error:
        run.record(f"{name}: the package", FAIL, f"{type(error).__name__}: {error}")
        return None
    if fingerprint(INPUTS[candidate]) != sources:
        run.record(f"{name}: the package", FAIL, "its sources changed during the build")
        return None
    (folder / "artifact.json").write_text(json.dumps(note, indent=1) + "\n")
    print(f"            {run.shown(package)}, {'+'.join(note['architectures'])}, {note['digest'][:12]}")
    return note | {"path": str(package)}
