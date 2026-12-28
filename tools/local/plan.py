#!/usr/bin/env python3
"""
Which checks a change needs. The one place that decides it, for `make` and for CI.

    python3 tools/local/plan.py ci       # in ci.yml: reads the event, and writes the lanes and a summary
    python3 tools/local/plan.py judge    # in ci.yml, at the end: compares the plan with what the jobs really did

A lane is one job of CI, and what stands for it here. `ROUTES` says which lanes a file needs. When it isn't sure, it's all of
them: for a file that no route knows, a history that isn't there, or an event that it can't read. docs/local-verification.md
explains the table, and says how to go back to checking everything.
"""

import json
import os
import re
import sys
from pathlib import Path

from steps import ROOT, git

# Each lane, and the job that does it. "group / job" is a job of a workflow that ci.yml calls.
LANES = {
    "core": "Formats, lints, tests and the oldest Rust for the core",
    "django": "The Django package, on SQLite and PostgreSQL",
    "linux": "The example on Linux: screens, package and installed app",
    "macos": "The example on macOS: screens, package and installed app",
    "android": "The example on Android: screens, package and installed app",
    "scenarios/cores": "The experiment's Rust, and its offline program",
    "scenarios/macos": "The scenarios with A, installed on macOS",
    "scenarios/android": "The scenarios with A, installed on Android",
    "gates/session": "The rules of signing in, and Linux's store for secrets",
    "gates/macos": "The two platform proofs on macOS",
    "gates/android": "The two platform proofs on Android",
}
ALWAYS = "documents"  # Not a lane: it takes seconds, and every change gets it.
NATIVE = ("linux", "macos", "android")
A = ("scenarios/macos", "scenarios/android")
SCENARIOS = ("scenarios/cores", *A)
GATES = ("gates/session", "gates/macos", "gates/android")
APPS = (*NATIVE, *A)

# What needs a Mac, and how to repeat it on one. GitHub's Macs are scarce, so a plan says for which file it asks for one.
MAC = {
    "macos": "make test-installed CANDIDATE=example",
    "scenarios/macos": "make test-installed CANDIDATE=a",
    "gates/macos": "by hand, as experiments/platform/README.md says",
}

# The first that fits decides. A new folder needs a line here: test_plan.py fails for a file that none knows.
ROUTES = [
    # Two tools that no check runs. test_plan.py fails if a workflow or another file here begins to use one.
    (r"tools/local/ci_times\.py$", (), "it only reports past runs"),
    (r"experiments/platform/tests/by_hand\.py$", (), "only a person runs it"),
    # How things are checked. A mistake here could hide any other.
    (r"\.github/|Makefile$|tools/local/", tuple(LANES), "how changes are checked"),
    # What both sides read. No screen, store or sign-in depends on it yet. When one does, its lanes belong here.
    (r"protocol/", ("django", "core"), "what goes over the wire"),
    # The README is part of the package. No client talks to this server yet, only to the examples in `protocol`.
    (r"django-fieldroom/|examples/inspections-server/|scripts/test-django\.sh$", ("django",), "the server"),
    # Prose. Only these kinds of files, so that something that runs doesn't get by in `docs`.
    (r".*\.md$|LICENSE$|\.gitignore$|docs/.*\.(jpg|png|svg)$|docs/milestones/0-renderer-comparison/", (), "prose or a closed study's evidence"),
    (r"experiments/renderers/(archive/|bridge/|dart_core/|flutter/|install-flutter\.sh$|change-cost/)", (), "archived, and `documents` checks that it's frozen"),
    # The device's core. Its portable part has no `std` and no SQLite, and tests/boundary.rs refuses code for one platform there, so
    # `core` shows on Linux what it does everywhere. The rest opens or writes the store, and the platforms differ in that.
    (r"crates/fieldroom-core/src/portable/.+\.rs$", ("core",), "decisions that are the same on every platform"),
    (r"crates/fieldroom-core/tests/", ("core",), "tests that need no platform"),
    (r"crates/fieldroom-(core|nsh)/|Cargo\.(toml|lock)$", ("core", *APPS), "a part of every app"),
    (r"scripts/install-nsh\.sh$", (*APPS, "gates/macos", "gates/android"), "the pinned NSH"),
    # The example.
    (r"examples/inspections/tests/installed_linux\.py$", ("core", "linux"), "Linux's driver"),
    (r"examples/inspections/tests/installed_macos\.swift$", ("core", "macos"), "macOS's driver"),
    (r"examples/inspections/tests/installed_android\.py$", ("core", "android"), "Android's driver"),
    (r"examples/inspections/src/ui/", (*APPS, "gates/macos", "gates/android"), "controls that three apps share"),
    (r"examples/inspections/src/", APPS, "screens that the example and A share"),
    (r"examples/inspections/", NATIVE, "the example"),
    # A, and the drivers that the platform proofs also use.
    (r"experiments/renderers/tests/device\.py$", (*A, "gates/macos", "gates/android"), "what the drivers share"),
    (r"experiments/renderers/tests/device_macos\.", ("scenarios/macos", "gates/macos"), "macOS's driver"),
    (r"experiments/renderers/tests/(device_android\.py|Nodes\.java)$", ("scenarios/android", "gates/android"), "Android's driver"),
    (r"experiments/renderers/", SCENARIOS, "the scenarios, or A"),
    (r"experiments/platform/ext/nsh-oauth2/src/android\.rs$", ("gates/session", "gates/android"), "Android's part of signing in"),
    (r"experiments/platform/", GATES, "the platform proofs"),
]


class Plan:
    """The lanes that were chosen, each with why."""

    def __init__(self, base, files=(), full=""):
        self.base, self.files, self.full = base, list(files), full
        self.why = {}
        for file in self.files:
            lanes, reason = route(file)
            for lane in lanes:
                self.why.setdefault(lane, []).append(f"{file}: {reason}")
        if full:
            self.why = {lane: [full] for lane in LANES}
        self.lanes = [lane for lane in LANES if lane in self.why]

    @property
    def apps(self):
        """The apps that the change is a part of, by the names that `tools/local` has for them."""
        return [app for app, lanes in {"example": NATIVE, "a": A}.items() if set(lanes) & set(self.lanes)]

    @property
    def mac(self):
        """For each job that needs a Mac: every file that asks for it, or why everything is checked."""
        return {lane: self.why[lane] for lane in MAC if lane in self.why}

    def mac_lines(self):
        if not self.mac:
            yield "No job needs a Mac."
            return
        yield f"{len(self.mac)} of {len(MAC)} jobs need a Mac:"
        for lane, reasons in self.mac.items():
            yield f"  {lane}, because of {'; '.join(reasons[:3])}{f'; and {len(reasons) - 3} more' if len(reasons) > 3 else ''}"
            yield f"    {LANES[lane]}. On a Mac: {MAC[lane]}"

    def data(self):
        return {"base": self.base, "full": self.full, "files": self.files, "lanes": self.lanes, "why": self.why, "mac": self.mac,
                "left_out": [lane for lane in LANES if lane not in self.why]}

    def lines(self):
        yield f"Compared with {self.base}: {len(self.files)} files"
        if self.full:
            yield f"Everything: {self.full}"
        yield f"  RUN   {ALWAYS:<18} every change gets it"
        for lane in LANES:
            if reasons := self.why.get(lane):
                more = f", and {len(reasons) - 1} more" if len(reasons) > 1 else ""
                yield f"  RUN   {lane:<18} {reasons[0]}{more}"
            else:
                yield f"  -     {lane:<18} nothing that it checks changed"
        yield from self.mac_lines()


def route(file):
    for pattern, lanes, reason in ROUTES:
        if re.match(pattern, file):
            return lanes, reason
    return tuple(LANES), "no route in tools/local/plan.py knows it"


def names(text):
    return set(filter(None, text.split("\0")))


def differ(*between, root):
    """Without renames, so a file that moved is both its old and its new path. A deleted one counts too."""
    return names(git("diff", "--no-renames", "--name-only", "-z", *between, "--", root=root))


def left_at(base, head, root):
    """Where `head` left `base`. An error if the history to say so isn't there."""
    if git("rev-parse", "--is-shallow-repository", root=root).strip() != "false":
        raise ValueError("this clone is shallow: `git fetch --unshallow`")
    return git("merge-base", base, head, root=root).strip()


def local(base, root=ROOT, full=False):
    """The change in this checkout: commits, what's staged, what isn't, and new files."""
    if full:
        return Plan(base, full="you asked for it")
    try:
        start = left_at(base, "HEAD", root)
        files = differ(start, root=root) | differ("--cached", start, root=root)
        files |= names(git("ls-files", "-z", "--others", "--exclude-standard", root=root))
    except Exception as error:  # noqa: BLE001
        return Plan(base, full=f"what changed since {base} isn't known. {explain(error)}")
    return Plan(f"{base}, at {start[:12]}", sorted(files))


def explain(error):
    said = (getattr(error, "stderr", "") or "").strip().splitlines()
    return said[-1] if said else f"{type(error).__name__}: {error}"


def commit(text):
    if not re.fullmatch(r"[0-9a-f]{40}", str(text)) or set(text) == {"0"}:
        raise ValueError(f"{text!r} is no commit to compare with")
    return text


def event(name, details, root=ROOT, full=False):
    """The change that an event of GitHub is about. Whatever isn't a pull request or a push to compare is checked fully."""
    if full:
        return Plan(name, full="the variable FIELDROOM_CI_FULL is set")
    if name not in ("pull_request", "push"):
        return Plan(name, full=f"a full run, by {name or 'an event without a name'}")
    try:
        if name == "pull_request":
            head = commit(details["pull_request"]["head"]["sha"])
            start = left_at(commit(details["pull_request"]["base"]["sha"]), head, root)
        else:
            start, head = commit(details["before"]), commit(details["after"])
            left_at(start, head, root)
        files = differ(start, head, root=root)
        if not files:
            raise ValueError("no file differs")
    except Exception as error:  # noqa: BLE001
        return Plan(name, full=f"what this {name} changed isn't known. {explain(error)}")
    return Plan(f"{start[:12]} to {head[:12]}", sorted(files))


def outcome(lane, needs):
    """What GitHub says about a lane's job. A called workflow gives the results of its jobs as outputs."""
    group, _, job = lane.partition("/")
    whole = needs.get(group, {}).get("result", "missing")
    if not job or whole in ("skipped", "missing"):
        return whole
    return (needs[group].get("outputs") or {}).get(job) or "missing"


def judge(needs, name):
    """What each job did, and what's wrong with that. Only a plan that was carried out is fine."""
    planned = needs.get("plan", {})
    if planned.get("result") != "success":
        return {}, [f"there's no plan: its job says {planned.get('result', 'missing')}"]
    try:
        lanes = json.loads(planned["outputs"]["lanes"])
        if not isinstance(lanes, list) or set(lanes) - set(LANES) or len(set(lanes)) != len(lanes):
            raise ValueError(lanes)
    except (KeyError, TypeError, ValueError) as error:
        return {}, [f"the plan can't be read: {type(error).__name__}: {error}"]
    # If GitHub finds no machine for one job of a called workflow, it gives the results of none.
    silent = {group: needs[group]["result"] for group in {lane.split("/")[0] for lane in lanes if "/" in lane}
              if needs.get(group, {}).get("result", "missing") not in ("success", "skipped", "missing") and not needs[group].get("outputs")}
    problems = [f"{group} says {said}, and GitHub gave no result for any of its jobs. The run's page has them" for group, said in sorted(silent.items())]
    if name not in ("pull_request", "push") and set(lanes) != set(LANES):
        problems.append(f"{name} has to check everything, and the plan doesn't")
    found = {ALWAYS: (True, outcome(ALWAYS, needs))}
    found |= {lane: (lane in lanes, outcome(lane, needs)) for lane in LANES}
    for lane, (chosen, said) in found.items():
        if lane.split("/")[0] in silent:
            found[lane] = (chosen, "not given")
        elif said != ("success" if chosen else "skipped"):
            problems.append(f"{lane} was {'chosen' if chosen else 'not chosen'}, and its job says {said}")
    known = {"plan", *(lane.split("/")[0] for lane in found)}
    for job in sorted(set(needs) | known):
        said = needs.get(job, {}).get("result", "missing")
        if job not in known:
            problems.append(f"{job} is a job that tools/local/plan.py doesn't know")
        elif said not in ("success", "skipped") and not any(line.startswith((f"{job} ", f"{job}/")) for line in problems):
            problems.append(f"{job} says {said}")
    return found, problems


def write(variable, text):
    if path := os.environ.get(variable):
        with open(path, "a", encoding="utf-8") as file:
            file.write(text + "\n")


def cell(text):
    """Somebody else's file name, for a table."""
    return re.sub(r"[^\w ./:,'()-]", "?", text)


def main(command):
    name = os.environ.get("GITHUB_EVENT_NAME", "")
    if command == "ci":
        try:
            details = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        except (KeyError, OSError, ValueError):
            details = {}
        plan = event(name, details, full=os.environ.get("FIELDROOM_CI_FULL", "") not in ("", "0"))
        # Not raw: a line that starts with `::` would be a command to GitHub.
        print("\n".join(cell(line) for line in plan.lines()))
        table = ["## The plan", "", f"Compared: {cell(plan.base)}, {len(plan.files)} files. {cell(plan.full)}", "", "| Job | Why |", "|---|---|"]
        table += [f"| {lane} | {cell(plan.why[lane][0]) if lane in plan.why else '*left out*'} |" for lane in LANES]
        table += ["", *(f"{'-' if line.startswith('  ') else ''} {cell(line.strip())}".strip() for line in plan.mac_lines())]
        write("GITHUB_STEP_SUMMARY", "\n".join(table))
        write("GITHUB_OUTPUT", f"lanes={json.dumps(plan.lanes)}")
        return 0
    if command == "judge":
        found, problems = judge(json.loads(os.environ["NEEDS"]), name)
        where = "/".join(os.environ.get(part, "") for part in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY"))
        sha = os.environ.get("HEAD_SHA") or os.environ.get("GITHUB_SHA", "")
        text = [f"## {'Not fine' if problems else 'Fine'}, for {sha[:12]}", "", *(f"- {problem}" for problem in problems), "",
                "| Job | Chosen | Result |", "|---|---|---|"]
        text += [f"| {lane} | {'yes' if chosen else 'no'} | {said} |" for lane, (chosen, said) in found.items()]
        text += ["", f"[All jobs]({where}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}). "
                     "docs/local-verification.md says how to repeat each one."]
        print("\n".join(text))
        write("GITHUB_STEP_SUMMARY", "\n".join(text))
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(" ".join(sys.argv[1:])))
