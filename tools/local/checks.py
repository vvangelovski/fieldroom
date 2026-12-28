"""What's fast: formats, lints, unit tests, links, and which of them a change asks for."""

import json
import os
import re
import shutil
from pathlib import Path

import targets
from steps import BLOCKED, FAIL, LOCAL, PASS, ROOT, git

GUIDE = ROOT / "docs/local-verification.md"
# The oldest and the newest, as in ci.yml: Python, Django.
DJANGO_VERSIONS = [("3.10", "5.2"), ("3.14", "6.1")]


def broken_links(root=ROOT):
    """Links in our documents to files that aren't there."""
    found = []
    for name in git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md", root=root).split("\0"):
        file = Path(root) / name
        if not name or not file.is_file():
            continue
        text = re.sub(r"```.*?```", "", file.read_text(), flags=re.DOTALL)
        for link in re.findall(r"\]\(([^)\s]+)\)", text):
            path = link.split("#")[0]
            if path and not re.match(r"[a-z]+:", path) and not (file.parent / path).exists():
                found.append(f"{name}: {link}")
    return found


def unmapped_jobs(root=ROOT, guide=GUIDE):
    """Jobs of the workflows without a row in the guide's table, as `file.yml`, `job`."""
    text, found = guide.read_text() if guide.exists() else "", []
    for file in sorted((Path(root) / ".github/workflows").glob("*.yml")):
        jobs = file.read_text().split("\njobs:\n", 1)[1]
        for name in re.findall(r"^  ([\w-]+):\s*$", jobs, re.MULTILINE):
            if not re.search(rf"^\| `{re.escape(file.name)}` \| `{re.escape(name)}` \|", text, re.MULTILINE):
                found.append(f"{file.name}: {name}")
    return found


def changed_archive(root=ROOT):
    """What's wrong with the archived clients, or an empty text. They're evidence, so they stay as they were measured."""
    note = json.loads((Path(root) / targets.ARCHIVE / "archive.json").read_text())
    if gone := [path for path in note["frozen"] if not (Path(root) / path).exists()]:
        return f"gone: {', '.join(gone)}. They're in {note['revision']}"
    if targets.fingerprint(note["frozen"], root) != note["fingerprint"]:
        return f"changed since {note['revision']}: {targets.ARCHIVE}/README.md says what to do"
    return ""


def documents(run, tools=True):
    links, jobs, archive = broken_links(), unmapped_jobs(), changed_archive()
    run.record("the archived clients are as they were", FAIL if archive else PASS, archive)
    run.record("links in documents", FAIL if links else PASS, "; ".join(links))
    run.record("each CI job is in the guide", FAIL if jobs else PASS, "; ".join(jobs))
    if tools:
        run.step("tests of these tools", ["python3", "-m", "unittest", "discover", "-s", "tools/local"], timeout=300)


def django(run, doctor, fast=False, postgresql=False):
    """
    The Django package. Mirrors the CI job `django`. `fast` is the oldest Django on SQLite, and with `postgresql` a run
    isn't whole without it.
    """
    if gone := doctor.need_uv():
        run.record("the Django package", BLOCKED, gone)
        return
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    ruff = ["uvx", re.search(r"ruff@[\d.]+", ci).group(0)]
    where = ["--config", "django-fieldroom/pyproject.toml", "django-fieldroom", "examples/inspections-server"]
    run.step("ruff, Django", [*ruff, "check", *where])
    run.step("ruff format, Django", [*ruff, "format", "--check", *where])
    for python, version in DJANGO_VERSIONS[:1] if fast else DJANGO_VERSIONS:
        command = ["scripts/test-django.sh", python, version]
        run.step(f"tests, Django {version}, SQLite", command, env=os.environ | {"FIELDROOM_DB": ""})
        if os.environ.get("FIELDROOM_DB") == "postgresql" and not fast:
            run.step(f"tests, Django {version}, PostgreSQL", command)
    if os.environ.get("FIELDROOM_DB") != "postgresql" and not fast:
        what, why = "commands that meet, on PostgreSQL", "FIELDROOM_DB doesn't name PostgreSQL, see django-fieldroom/README.md"
        if postgresql:
            run.record(what, BLOCKED, f"{why}. CI job `django`")
        else:
            run.not_here(what, why, "CI job `django`")


def nsh_check(run, folder, env):
    # NSH downloads its own TypeScript. Where that's blocked, NSH_TSC can name another one.
    chosen = ["--tsc", env["NSH_TSC"]] if env.get("NSH_TSC") else []
    name = f"nsh check {folder}"
    run.step(name, ["nsh", "check", folder, *chosen], env=env)
    log = max((run.folder / "logs").iterdir(), key=lambda path: path.name)
    if "skipped the type check" in log.read_text(errors="replace"):
        run.record(f"{name}: types", BLOCKED, "nsh couldn't download TypeScript and went on without. Set NSH_TSC to a tsc")


def able(run, doctor, what, *needs):
    gone = [problem for need in needs if (problem := getattr(doctor, f"need_{need}")())]
    return not gone or run.record(what, BLOCKED, "; ".join(gone))


def ours():
    return targets.environment() | {"CARGO_TARGET_DIR": str(ROOT / "target")}


def core(run, doctor, fast=False):
    """The Rust core. Mirrors the CI job `core`. It needs neither NSH nor a platform's tools."""
    if not able(run, doctor, "the Rust core", "rust", "lints"):
        return
    env = ours()
    run.step("cargo fmt", ["cargo", "fmt", "--all", "--check"], env=env)
    run.step("clippy, core", ["cargo", "clippy", "-p", "fieldroom-core", "--all-targets", "--locked", "--", "-D", "warnings"], env=env)
    run.step("tests, core", ["cargo", "test", "-p", "fieldroom-core", "--locked"], env=env)
    alone = ["-p", "fieldroom-core", "--locked", "--no-default-features"]  # Only src/portable, without SQLite and std.
    run.step("clippy, portable", ["cargo", "clippy", *alone, "--all-targets", "--", "-D", "warnings"], env=env)
    run.step("tests, portable", ["cargo", "test", *alone], env=env)
    if not fast and able(run, doctor, "the oldest Rust", "oldest_rust"):
        oldest = re.search(r'rust-version = "([\d.]+)"', (ROOT / "Cargo.toml").read_text()).group(1)
        run.step("the oldest Rust", ["cargo", f"+{oldest}", "check", "-p", "fieldroom-core", "--locked"], env=env)


BRIDGE = ("rust", "lints", "nsh", *(["linux"] if targets.HOST == "linux" else []))  # What `bridge` needs.


def bridge(run, doctor, apps, fast=False):
    """The bridge to NSH, and the types of the screens."""
    if not able(run, doctor, "the bridge to NSH", *BRIDGE):
        return
    env = ours()
    if not fast:
        run.step("clippy, workspace", ["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"], env=env)
    for one, folder in {"example": "examples/inspections", "a": "experiments/renderers/nsh"}.items():
        if one in apps:
            nsh_check(run, folder, env)


def session(run, doctor):
    """The rules of signing in, without an app. Mirrors the job `session` of platform-gates.yml, without Linux's own store."""
    if not able(run, doctor, "the rules of signing in", "rust", "lints"):
        return
    folder, place = ROOT / "experiments/platform", LOCAL / "identity"
    if not (place / "bin/python").exists() and not run.step("a Python for the identity service", ["python3", "-m", "venv", place]):
        return
    if not run.step("the identity service's packages", [place / "bin/python", "-m", "pip", "install", "-q", "-r", folder / "identity/requirements.txt"]):
        return
    env = {name: value for name, value in targets.environment().items() if name != "CARGO_TARGET_DIR"}
    env["IDENTITY_PYTHON"] = str(place / "bin/python")
    for name, command in {"cargo fmt, session": ["fmt", "--check"], "tests, session": ["test", "--locked"],
                          "clippy, session": ["clippy", "--all-targets", "--all-features", "--locked", "--", "-D", "warnings"]}.items():
        run.step(name, ["cargo", *command], cwd=folder / "session", env=env)


def check(run, doctor, apps):
    """The fast checks of the parts that some apps are made of. Mirrors the CI jobs `core` and `scenarios / cores`."""
    documents(run)
    apps = set(apps)
    if apps & {"example", "a", "b"}:
        core(run, doctor)
    if apps & {"example", "a"}:
        bridge(run, doctor, apps)
    experiment(run, doctor, apps)


def experiment(run, doctor, apps):
    """What the experiment's apps are made of. For A it's the CI job `scenarios / cores`."""
    where = targets.EXPERIMENT
    plain = {name: value for name, value in targets.environment().items() if name != "CARGO_TARGET_DIR"}
    answers = {}
    if apps & {"a", "b"} and able(run, doctor, "the experiment's Rust", "rust", "lints"):
        run.step("clippy, experiment", ["cargo", "clippy", "--all-targets", "--locked", "--", "-D", "warnings"], cwd=where / "rust", env=plain)
        run.step("tests, experiment", ["cargo", "test", "--locked"], cwd=where / "rust", env=plain)
        if run.step("the offline program in Rust", ["cargo", "build", "--locked"], cwd=where / "rust", env=plain):
            answers["rust"] = [where / "rust/target/debug/commands"]
    flutter = apps & {"b", "c"} and able(run, doctor, "the Flutter parts", "flutter")
    if flutter and "c" in apps:
        dart(run, "dart_core", where / "dart_core", plain)
        made = run.folder / "commands"
        if run.step("the offline program in Dart", ["dart", "build", "cli", "-t", "bin/commands.dart", "-o", made], cwd=where / "dart_core", env=plain):
            answers["dart"] = [made / "bundle/bin/commands"]
    if flutter and "b" in apps and able(run, doctor, "B's bridge", "bridge_rust"):
        dart(run, "bridge", where / "bridge", plain)
    if flutter:
        ui = where / "flutter/ui"
        if run.step("packages, ui", ["flutter", "pub", "get"], cwd=ui, env=plain):
            run.step("analysis, ui", ["flutter", "analyze"], cwd=ui, env=plain)
            run.step("tests, ui", ["flutter", "test"], cwd=ui, env=plain)
    said = {}
    for language, program in answers.items():
        out = run.folder / f"offline-{language}.json"
        if run.step(f"offline scenarios, {language}", ["python3", where / "tests/offline.py", out, *program], env=plain):
            said[language] = out.read_bytes()
    if len(answers) == 2 and len(said) == 2:
        same = said["rust"] == said["dart"]
        run.record("Rust and Dart give the same outcomes", PASS if same else FAIL)
    shutil.rmtree(run.folder / "commands", ignore_errors=True)


def dart(run, name, folder, env):
    if run.step(f"packages, {name}", ["dart", "pub", "get", "--enforce-lockfile"], cwd=folder, env=env):
        run.step(f"analysis, {name}", ["dart", "analyze", "--fatal-infos"], cwd=folder, env=env)
        run.step(f"tests, {name}", ["dart", "test"], cwd=folder, env=env)
