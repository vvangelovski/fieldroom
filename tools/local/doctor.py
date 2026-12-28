"""What each platform and app needs on this machine, and how to get what's missing. It changes nothing."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import targets
from steps import LOCAL, ROOT

IMAGE_API = "android-34"
ABI = {"arm64": "arm64-v8a"}.get(targets.ARCH, targets.ARCH)
IMAGE = f"system-images;{IMAGE_API};google_apis;{ABI}"
# From renderers-android.yml.
SDK_PARTS = {"platforms/android-36": "platforms;android-36", "build-tools/35.0.1": "build-tools;35.0.1"}
EMULATOR_PARTS = {"platform-tools/adb": "platform-tools", "emulator/emulator": "emulator",
                  f"system-images/{IMAGE_API}/google_apis/{ABI}": IMAGE}
NDK = "28.2.13676358"  # NSH takes the one there is. This is the one the study was built with.
SPACE = 20  # GB. The first builds of all four apps of the study took about that, and nobody measured two.


def ask(*command, env=None, cwd=None, timeout=120):
    """The output of a command, or None if it isn't there or fails."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env or targets.environment(),
                              cwd=cwd or ROOT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (done.stdout + done.stderr).strip() if done.returncode == 0 else None


def compiled():
    """macos.swift as a program, made again when it changed."""
    source, made = Path(__file__).with_name("macos.swift"), LOCAL / "bin/macos"
    if not made.exists() or made.stat().st_mtime < source.stat().st_mtime:
        made.parent.mkdir(parents=True, exist_ok=True)
        if ask("swiftc", "-O", "-o", str(made), str(source), timeout=300) is None:
            return None
    return made


class Doctor:
    """Each check is asked once. `None` is fine, and a text says what's wrong and what to do."""

    def __init__(self):
        self._known = {}

    def _once(self, key, look):
        if key not in self._known:
            self._known[key] = look()
        return self._known[key]

    def __getattr__(self, name):
        if name.startswith("need_"):
            look = getattr(type(self), name[5:])
            return lambda: self._once(name, lambda: look(self))
        raise AttributeError(name)

    # Tools

    def python(self):
        if sys.version_info >= (3, 9):
            return None
        found = ".".join(map(str, sys.version_info[:3]))
        return f"`python3` is {found}, and this needs 3.9 or newer: with pyenv, `pyenv local <version>` chooses one for this folder"

    def rust(self):
        said = ask("cargo", "--version")
        if not said:
            return "Rust is missing: https://rustup.rs, then `rustup toolchain install stable`"
        wanted = re.search(r'rust-version = "([\d.]+)"', (ROOT / "Cargo.toml").read_text()).group(1)
        found = re.search(r"(\d+)\.(\d+)", said).groups()
        if tuple(map(int, found)) < tuple(map(int, wanted.split(".")[:2])):
            return f"Rust {wanted} or newer is missing, this is {'.'.join(found)}: `rustup update stable`"
        return None

    def uv(self):
        return None if ask("uv", "--version") else "uv is missing, for the Django package: https://docs.astral.sh/uv/"

    def lints(self):
        fine = ask("cargo", "clippy", "--version") and ask("cargo", "fmt", "--version")
        return None if fine else "rustfmt or Clippy is missing: `rustup component add rustfmt clippy`"

    def oldest_rust(self):
        wanted = re.search(r'rust-version = "([\d.]+)"', (ROOT / "Cargo.toml").read_text()).group(1)
        fine = ask("cargo", f"+{wanted}", "--version")
        return None if fine else f"Rust {wanted} is missing: `rustup toolchain install {wanted} --profile minimal`"

    def bridge_rust(self):
        folder = targets.EXPERIMENT / "bridge/rust"
        text = (folder / "rust-toolchain.toml").read_text()
        wanted = re.search(r'channel = "([\d.]+)"', text).group(1)
        # Without rustup's help, which would install it by itself.
        if wanted not in (ask("rustup", "toolchain", "list") or ""):
            return f"Rust {wanted} for B is missing: `(cd experiments/renderers/bridge/rust && rustup toolchain install)`"
        there = (ask("rustup", "target", "list", "--installed", "--toolchain", wanted) or "").split()
        if gone := set(re.findall(r'^\s+"([\w-]+)"', text, re.MULTILINE)) - set(there):
            return f"targets for B are missing: `rustup target add --toolchain {wanted} {' '.join(sorted(gone))}`"
        return None

    def android_rust(self):
        wanted = "aarch64-linux-android" if targets.ARCH == "arm64" else "x86_64-linux-android"
        there = (ask("rustup", "target", "list", "--installed") or "").split()
        return None if wanted in there else f"Rust's target is missing: `rustup target add {wanted}`"

    def nsh(self):
        wanted, said = targets.pin("scripts/install-nsh.sh"), ask("nsh", "--version")
        return None if said and wanted in said else f"nsh {wanted} is missing{f', this is {said}' if said else ''}: `make tools`"

    def flutter(self):
        wanted = targets.pin("experiments/renderers/install-flutter.sh")
        said = re.search(r'"frameworkVersion":\s*"([\d.]+)', ask("flutter", "--version", "--machine") or "")
        if said and said.group(1) == wanted:
            return None
        if not said and shutil.which("flutter", path=targets.environment()["PATH"]):
            return "Flutter is there and doesn't run: `flutter --version` says why"
        return f"Flutter {wanted} is missing{f', this is {said.group(1)}' if said else ''}: `make tools`"

    # Platforms

    def linux(self):
        if not ask("pkg-config", "--atleast-version=4.14", "gtk4") is not None:
            return "GTK 4.14 or newer is missing: `sudo apt-get install libgtk-4-dev`"
        return None

    def linux_flutter(self):
        gone = [name for name in ("cmake", "ninja", "clang") if not shutil.which(name)]
        gone += [] if ask("pkg-config", "--exists", "gtk+-3.0") is not None else ["libgtk-3-dev"]
        return f"missing for Flutter: {', '.join(gone)}: `sudo apt-get install cmake ninja-build clang libgtk-3-dev`" if gone else None

    def system_python(self):
        """The one that the system's accessibility library was installed for. /usr/bin may have others."""
        load = "import gi; gi.require_version('Atspi', '2.0'); from gi.repository import Atspi"
        found = ["/usr/bin/python3", *sorted(str(path) for path in Path("/usr/bin").glob("python3.[0-9][0-9]"))]
        return next((one for one in found if ask(one, "-c", load) is not None), None)

    def linux_display(self):
        gone = [name for name in ("xvfb-run", "dbus-run-session", "xdotool", "xclip", "import") if not shutil.which(name)]
        gone += [] if self.need_system_python() else ["Atspi for the system's Python"]
        packages = "xvfb dbus-x11 at-spi2-core gir1.2-atspi-2.0 python3-gi xdotool xclip imagemagick"
        return f"missing: {', '.join(gone)}: `sudo apt-get install {packages}`" if gone else None

    def xcode(self):
        if ask("xcodebuild", "-version"):
            ready = ask("xcodebuild", "-checkFirstLaunchStatus") is not None
            return None if ready else "Xcode isn't set up yet: `sudo xcodebuild -runFirstLaunch`"
        if found := sorted(Path("/Applications").glob("Xcode*.app")):
            return f"Xcode is installed and not chosen: `sudo xcode-select -s '{found[-1]}'`, then `sudo xcodebuild -runFirstLaunch`"
        return "Xcode is missing: install it from the App Store"

    def swift(self):
        return None if ask("swiftc", "--version") else "swiftc is missing: `xcode-select --install`"

    def session(self):
        """What macOS says about this terminal, as a dictionary, or None."""
        made = compiled()
        said = made and ask(str(made), "session")
        return json.loads(said) if said else None

    def macos_driver(self):
        said = self.need_session()
        if said is None:
            return "macOS can't be asked about permissions: tools/local/macos.swift doesn't compile or run"
        if not said["screen"]:
            return "the screen is locked, or nobody is logged in at it: unlock it"
        if not said["accessibility"]:
            return ("this terminal may not use other apps: allow it in System Settings > Privacy & Security > Accessibility, "
                    "then start it again")
        return None

    def sdk(self):
        return None if targets.android_sdk() else (
            "the Android SDK is missing: install Android Studio or the command line tools, and set ANDROID_HOME")

    def _parts(self, parts):
        sdk = targets.android_sdk()
        gone = [name for path, name in parts.items() if sdk and not (sdk / path).exists()]
        names = " ".join(f'"{name}"' for name in gone)
        return f"parts of the Android SDK are missing: `sdkmanager --sdk_root={sdk} {names}`" if gone else None

    def sdk_parts(self):
        return self._parts(SDK_PARTS)

    def ndk(self):
        sdk = targets.android_sdk()
        known = any(os.environ.get(name) for name in ("ANDROID_NDK_HOME", "ANDROID_NDK_ROOT", "ANDROID_NDK"))
        return None if known or sdk and any((sdk / "ndk").glob("*")) else (
            f"the Android NDK is missing: `sdkmanager --sdk_root={sdk or '<the SDK>'} \"ndk;{NDK}\"`")

    def java(self):
        said = re.search(r'version "(\d+)', ask("java", "-version") or "")
        if said and int(said.group(1)) >= 17:
            return None
        found = f"Java is {'version ' + said.group(1) if said else 'missing'}, and Android needs a JDK, 17 or newer"
        return f"{found}: install one, and link it for this checkout only with `ln -s <its JAVA_HOME> .local/jdk`"

    def emulator_parts(self):
        if gone := self._parts(EMULATOR_PARTS):
            return gone
        return None if avdmanager() else "avdmanager is missing: `sdkmanager \"cmdline-tools;latest\"`"

    def virtualization(self):
        fine = targets.HOST != "linux" or os.access("/dev/kvm", os.R_OK | os.W_OK)
        return None if fine else "the emulator needs /dev/kvm, and this user can't open it"

    def devices(self):
        """The drivers and nsh use the one device there is. With another, that could be somebody's phone."""
        said = ask("adb", "devices") or ""
        count = sum(line.endswith(("device", "unauthorized", "offline")) for line in said.splitlines()[1:])
        return f"{count} Android device or emulator is connected already: unplug or stop it" if count else None

    def port(self):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", 8765))
            except OSError:
                return "port 8765 is taken, and the tests' server needs it: `lsof -i :8765`"
        return None

    # Together

    def missing(self, target, candidate, installed=False):
        """What's in the way of building an app here, or of using it when it's installed."""
        needs = ["python"]
        needs += {"example": ["rust", "nsh"], "a": ["rust", "nsh"], "b": ["rust", "bridge_rust", "flutter"], "c": ["flutter"]}[candidate]
        if target == "linux":
            needs += ["linux"] if candidate in ("example", "a") else ["linux_flutter"]
            needs += ["linux_display"] if installed else []
        elif target == "macos":
            needs += ["swift"] + (["xcode"] if candidate in ("b", "c") else [])
            needs += ["macos_driver"] if installed else []
        else:
            needs += ["sdk", "sdk_parts", "ndk", "java"] + (["android_rust"] if candidate in ("example", "a") else [])
            needs += ["emulator_parts", "virtualization"] if installed else []
        return [problem for need in needs if (problem := getattr(self, f"need_{need}")())]

    def report_lanes(self, run, lanes):
        """What some lanes of the plan need, and nothing about the others. `lanes` has the app and platform of each, or None."""
        if not lanes:
            run.record("documents", "pass", "nothing else is needed for this change")
        for lane, app in lanes.items():
            if app and (why := targets.unsupported(app[1])):
                run.record(lane, "unsupported", f"{why}. {targets.lane_job(lane)}")
                continue
            if app:
                gone = self.missing(app[1], app[0], installed=True)
            else:
                needs = {"django": ["uv"], "core": ["rust", "lints", "oldest_rust"]}.get(lane, ["rust", "lints"])
                gone = [problem for need in ["python", *needs] if (problem := getattr(self, f"need_{need}")())]
            run.record(lane, "blocked" if gone else "pass", "; ".join(gone))
            if lane == "django" and os.environ.get("FIELDROOM_DB") != "postgresql":
                run.note("django: for the tests on PostgreSQL, FIELDROOM_DB has to name it, see django-fieldroom/README.md")
            if lane in ("gates/macos", "gates/android"):
                run.note(f"{lane}: by hand only, experiments/platform/README.md says what else it needs")

    def report(self, run, platforms, candidates, asked):
        """The platforms that were asked for have to be ready. Of the others it's only said."""
        def line(name, *command):
            said = [text for text in (ask(*command) or "missing").splitlines() if not text.startswith("Picked up")]
            print(f"  {name:<9}{said[0]}")

        free = shutil.disk_usage(ROOT).free / 1e9
        print(f"This machine: {targets.HOST} on {targets.ARCH}, {os.cpu_count()} processors, {free:.0f} GB free")
        if targets.HOST == "macos":
            line("macOS", "sw_vers", "-productVersion")
            print(f"  Xcode    {(ask('xcodebuild', '-version') or self.need_xcode()).splitlines()[0]}")
            line("Swift", "swiftc", "--version")
        line("Rust", "cargo", "--version")
        line("nsh", "nsh", "--version")
        line("uv", "uv", "--version")
        if set(candidates) & set(targets.ARCHIVED):  # Asking Flutter can make it download things.
            line("Flutter", "flutter", "--version")
        line("Java", "java", "-version")
        line("adb", "adb", "--version")
        if free < SPACE:
            run.note(f"{free:.0f} GB are free. The first builds of everything want about {SPACE}")
        wanting = {}
        for target in platforms:
            for candidate in candidates:
                name = f"{candidate} for {target}"
                if why := targets.unsupported(target):
                    gone = [why]
                else:
                    gone = self.missing(target, candidate, installed=True)
                    for problem in gone:
                        wanting.setdefault(problem, []).append(name)
                if gone and target not in asked:
                    run.not_here(name, gone[0] if targets.unsupported(target) else f"{len(gone)} things are missing", targets.job(candidate, target))
                else:
                    run.record(name, "unsupported" if targets.unsupported(target) else "blocked" if gone else "pass", "; ".join(gone))
        if wanting:
            print("\nWhat to do:")
            for problem, names in wanting.items():
                print(f"  {problem}\n    for {', '.join(names)}")
        if busy := self.need_port():
            run.note(busy)
        if "android" in platforms and targets.android_sdk() and (busy := self.need_devices()):
            run.note(busy)
        if targets.HOST == "macos" and (said := self.need_session()):
            if not said["screen_recording"]:
                run.note("no pictures of the app without Screen Recording under Privacy & Security for this terminal")
            if not said["keyboard"].endswith((".US", ".ABC")):
                run.note(f"R13 composes an accent as on a US keyboard, and the layout is {said['keyboard']}")


def avdmanager():
    sdk = targets.android_sdk()
    found = sorted(sdk.glob("cmdline-tools/*/bin/avdmanager")) if sdk else []
    return str(found[-1]) if found else None
