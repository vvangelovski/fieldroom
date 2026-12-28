"""What's fast: formats, lints, unit tests, links, and which of them a change asks for."""

import json
import os
import re
import shutil
from pathlib import Path

import targets
from steps import BLOCKED, FAIL, PASS, ROOT, git

GUIDE = ROOT / "docs/local-verification.md"
ALL = set(targets.MAINTAINED)
# The first that fits says which apps a changed file reaches. Documents, these tools and
# the archive reach none.
REACH = [
    (r".*\.md$|LICENSE$|docs/|tools/local/|Makefile$|\.github/|\.gitignore$", set()),
    (r"crates/|Cargo\.(toml|lock)$", {"example", "a"}),
    (r"scripts/install-nsh\.sh$", {"example", "a"}),
    (r"examples/inspections/src/", {"example", "a"}),  # The two have the same controls.
    (r"examples/inspections/", {"example"}),
    (r"django-fieldroom/|protocol/|examples/inspections-server/|scripts/test-django\.sh$", set()),  # No app. See DJANGO.
    (r"experiments/renderers/(archive/|bridge/|dart_core/|flutter/|install-flutter\.sh$)", set()),
    (r"experiments/renderers/", {"a"}),
    (r"experiments/platform/", set()),  # It has no command here. `make verify` says so.
]
# What the Django package's tests read. They need none of the apps.
DJANGO = r"(django-fieldroom/|protocol/|examples/inspections-server/|scripts/test-django\.sh$)(?!.*\.md$)"
# The oldest and the newest, as in ci.yml: Python, Django.
DJANGO_VERSIONS = [("3.10", "5.2"), ("3.14", "6.1")]


def reached(files):
    """The apps that changed files are a part of. A file that nobody thought of reaches all."""
    found = set()
    for file in files:
        found |= next((apps for pattern, apps in REACH if re.match(pattern, file)), ALL)
    return [one for one in targets.INPUTS if one in found]


def changed(base):
    """Files that differ from where this branch left `base`, committed or not."""
    start = git("merge-base", "HEAD", base).strip()
    names = git("diff", "--name-only", "-z", start) + git("ls-files", "-z", "--others", "--exclude-standard")
    return sorted(filter(None, set(names.split("\0"))))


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


def documents(run):
    links, jobs, archive = broken_links(), unmapped_jobs(), changed_archive()
    run.record("the archived clients are as they were", FAIL if archive else PASS, archive)
    run.record("links in documents", FAIL if links else PASS, "; ".join(links))
    run.record("each CI job is in the guide", FAIL if jobs else PASS, "; ".join(jobs))
    run.step("tests of these tools", ["python3", "-m", "unittest", "discover", "-s", "tools/local"], timeout=300)


def reaches_django(files):
    return any(re.match(DJANGO, file) for file in files)


def django(run, doctor):
    """The Django package. Mirrors the CI job `django`."""
    if gone := doctor.need_uv():
        run.record("the Django package", BLOCKED, gone)
        return
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    ruff = ["uvx", re.search(r"ruff@[\d.]+", ci).group(0)]
    where = ["--config", "django-fieldroom/pyproject.toml", "django-fieldroom", "examples/inspections-server"]
    run.step("ruff, Django", [*ruff, "check", *where])
    run.step("ruff format, Django", [*ruff, "format", "--check", *where])
    for python, version in DJANGO_VERSIONS:
        command = ["scripts/test-django.sh", python, version]
        run.step(f"tests, Django {version}, SQLite", command, env=os.environ | {"FIELDROOM_DB": ""})
        if os.environ.get("FIELDROOM_DB") == "postgresql":
            run.step(f"tests, Django {version}, PostgreSQL", command)
    if os.environ.get("FIELDROOM_DB") != "postgresql":
        why = "FIELDROOM_DB doesn't name PostgreSQL, see django-fieldroom/README.md"
        run.not_here("commands that meet, on PostgreSQL", why, "CI job `django`")


def nsh_check(run, folder, env):
    # NSH downloads its own TypeScript. Where that's blocked, NSH_TSC can name another one.
    chosen = ["--tsc", env["NSH_TSC"]] if env.get("NSH_TSC") else []
    name = f"nsh check {folder}"
    run.step(name, ["nsh", "check", folder, *chosen], env=env)
    log = max((run.folder / "logs").iterdir(), key=lambda path: path.name)
    if "skipped the type check" in log.read_text(errors="replace"):
        run.record(f"{name}: types", BLOCKED, "nsh couldn't download TypeScript and went on without. Set NSH_TSC to a tsc")


def check(run, doctor, apps):
    """The fast checks of the parts that some apps are made of. Mirrors the CI jobs `core` and `cores`."""
    documents(run)
    env = targets.environment()
    apps = set(apps)
    ours = env | {"CARGO_TARGET_DIR": str(ROOT / "target")}

    def able(what, *needs):
        gone = [problem for need in needs if (problem := getattr(doctor, f"need_{need}")())]
        return not gone or run.record(what, BLOCKED, "; ".join(gone))

    if apps & {"example", "a", "b"} and able("the Rust core", "rust", "lints"):
        run.step("cargo fmt", ["cargo", "fmt", "--all", "--check"], env=ours)
        run.step("clippy, core", ["cargo", "clippy", "-p", "fieldroom-core", "--all-targets", "--locked", "--", "-D", "warnings"], env=ours)
        run.step("tests, core", ["cargo", "test", "-p", "fieldroom-core", "--locked"], env=ours)
        if able("the oldest Rust", "oldest_rust"):
            oldest = re.search(r'rust-version = "([\d.]+)"', (ROOT / "Cargo.toml").read_text()).group(1)
            run.step("the oldest Rust", ["cargo", f"+{oldest}", "check", "-p", "fieldroom-core", "--locked"], env=ours)
    if apps & {"example", "a"} and able("the bridge to NSH", "rust", "lints", "nsh", *(["linux"] if targets.HOST == "linux" else [])):
        run.step("clippy, workspace", ["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"], env=ours)
        for one, folder in {"example": "examples/inspections", "a": "experiments/renderers/nsh"}.items():
            if one in apps:
                nsh_check(run, folder, ours)

    where = targets.EXPERIMENT
    plain = {name: value for name, value in env.items() if name != "CARGO_TARGET_DIR"}
    answers = {}
    if apps & {"a", "b"} and able("the experiment's Rust", "rust", "lints"):
        run.step("clippy, experiment", ["cargo", "clippy", "--all-targets", "--locked", "--", "-D", "warnings"], cwd=where / "rust", env=plain)
        run.step("tests, experiment", ["cargo", "test", "--locked"], cwd=where / "rust", env=plain)
        if run.step("the offline program in Rust", ["cargo", "build", "--locked"], cwd=where / "rust", env=plain):
            answers["rust"] = [where / "rust/target/debug/commands"]
    flutter = apps & {"b", "c"} and able("the Flutter parts", "flutter")
    if flutter and "c" in apps:
        dart(run, "dart_core", where / "dart_core", plain)
        made = run.folder / "commands"
        if run.step("the offline program in Dart", ["dart", "build", "cli", "-t", "bin/commands.dart", "-o", made], cwd=where / "dart_core", env=plain):
            answers["dart"] = [made / "bundle/bin/commands"]
    if flutter and "b" in apps and able("B's bridge", "bridge_rust"):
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
