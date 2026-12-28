"""One run of a command: its steps, their logs, and an honest summary, also when it's cut short."""

import json
import os
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LOCAL = ROOT / ".local"

PASS = "pass"
FAIL = "fail"
BLOCKED = "blocked"  # Possible on this machine, but something is missing.
UNSUPPORTED = "unsupported"  # Not possible on this machine at all.
UNTESTED = "untested"  # The driver of this platform can't try it.


def git(*command, root=ROOT):
    return subprocess.run(["git", *command], cwd=root, capture_output=True, text=True, check=True).stdout


def revision(root=ROOT):
    return {"commit": git("rev-parse", "HEAD", root=root).strip(),
            "dirty": bool(git("status", "--porcelain", root=root).strip())}


def end_group(process):
    """Ends what a step started, and nothing else: each has a process group of its own."""
    for number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, number)
        except (ProcessLookupError, PermissionError):
            break
        end = time.monotonic() + 3
        while process.poll() is None and time.monotonic() < end:
            time.sleep(0.05)
    process.wait()


class Run:
    def __init__(self, command, arguments, runs=LOCAL / "runs", root=ROOT):
        self.command = " ".join([f"python3 tools/local {command}", *arguments])
        self.root = root
        self.started = datetime.now(timezone.utc)
        name = f"{self.started:%Y%m%d-%H%M%S}-{command}"
        for number in range(1000):
            self.folder = Path(runs) / (f"{name}-{number}" if number else name)
            try:
                self.folder.mkdir(parents=True)
                break
            except FileExistsError:
                continue
        self.revision = revision(root)
        self._tree = git("status", "--porcelain", root=root)
        self.steps = []
        self.elsewhere = []  # What was never asked of this run, and who checks it.
        self.notes = []

    def shown(self, path):
        try:
            return str(Path(path).relative_to(self.root))
        except ValueError:
            return str(path)

    def record(self, name, status, why="", **more):
        self.steps.append({"name": name, "status": status, "why": why, **more})
        print(f"{status.upper():<12}{name}{': ' + why if why else ''}", flush=True)
        return status == PASS

    def step(self, name, command, cwd=None, env=None, timeout=1800, output=None):
        """Runs a command to its end or the timeout. Its output goes to a log, and stdout to `output` if given."""
        log = self.folder / "logs" / f"{len(self.steps):02}-{''.join(c if c.isalnum() else '-' for c in name)}.log"
        log.parent.mkdir(exist_ok=True)
        command = [str(part) for part in command]
        print(f"...         {name}", flush=True)
        started = time.monotonic()
        with log.open("wb") as errors, open(output or os.devnull, "wb") as answers:
            errors.write(f"$ {' '.join(command)}\n".encode())
            errors.flush()
            try:
                process = subprocess.Popen(
                    command, cwd=cwd or self.root, env=env, stdin=subprocess.DEVNULL,
                    stdout=answers if output else errors, stderr=errors, start_new_session=True)
            except OSError as error:
                return self.record(name, BLOCKED, f"{command[0]} can't be started: {error.strerror}", command=command)
            try:
                code = process.wait(timeout)
                why = f"exit status {code}" if code else ""
            except subprocess.TimeoutExpired:
                code, why = None, f"stopped after {timeout} s"
            finally:
                end_group(process)
        seconds = round(time.monotonic() - started, 1)
        if why:
            print("\n".join(log.read_text(errors="replace").splitlines()[-25:]), flush=True)
        return self.record(name, FAIL if why else PASS, why, seconds=seconds, log=self.shown(log), command=command)

    def not_here(self, what, why, job):
        self.elsewhere.append({"what": what, "why": why, "job": job})

    def note(self, text):
        self.notes.append(text)
        print(f"note        {text}", flush=True)

    def finish(self):
        """Writes the summary. 0 if all that was asked passed, 1 after a failure, 2 if something wasn't run."""
        if git("status", "--porcelain", root=self.root) != self._tree:
            self.record("the working tree is as it was", FAIL, "this run changed it, or somebody did meanwhile: see `git status`")
        statuses = [step["status"] for step in self.steps]
        code = 1 if FAIL in statuses else 0 if statuses and set(statuses) == {PASS} else 2
        result = {0: "passed", 1: "failed", 2: "incomplete"}[code]
        whole = {
            "command": self.command, "result": result, "revision": self.revision, "started": self.started.isoformat(),
            "ended": datetime.now(timezone.utc).isoformat(), "steps": self.steps, "not_covered_here": self.elsewhere,
            "notes": self.notes,
        }
        (self.folder / "summary.json").write_text(json.dumps(whole, indent=1, ensure_ascii=False) + "\n")
        lines = [f"# {result.capitalize()}: `{self.command}`", "",
                 f"Revision `{self.revision['commit'][:12]}`{', with uncommitted changes' if self.revision['dirty'] else ''}. "
                 f"{self.started:%Y-%m-%d %H:%M} UTC.", "", "| Step | Result | |", "|---|---|---|"]
        lines += [f"| {s['name']} | {s['status']} | {s['why'] or (str(s['seconds']) + ' s' if 'seconds' in s else '')} |"
                  for s in self.steps]
        if self.elsewhere:
            lines += ["", "## Not covered by this run", ""]
            lines += [f"- {e['what']}: {e['why']}. {e['job']}" for e in self.elsewhere]
        if self.notes:
            lines += ["", "## Notes", "", *(f"- {note}" for note in self.notes)]
        (self.folder / "summary.md").write_text("\n".join(lines) + "\n")
        for entry in self.elsewhere:
            print(f"NOT HERE    {entry['what']}: {entry['why']}. {entry['job']}")
        counts = ", ".join(f"{statuses.count(status)} {status}" for status in dict.fromkeys(statuses)) or "nothing was run"
        print(f"\n{result.upper()} ({counts}). {self.shown(self.folder / 'summary.md')}")
        return code
