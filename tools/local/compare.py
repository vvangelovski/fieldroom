"""Measures the NSH client, or the study's clients in turn on one machine: trials, build times in a copy, one report."""

import json
import os
import shutil
import statistics
import time
from pathlib import Path

import apps
import doctor as doctor_module
import targets
from emulator import Emulator, NoEmulator
from steps import BLOCKED, LOCAL, ROOT, git

LAUNCHES = 2  # In each trial. Five trials give the ten launches that the experiment's measure.py takes.
IDLE = 10  # Seconds.
MB = 1024 * 1024


def rotated(candidates, number):
    shift = number % len(candidates)
    return candidates[shift:] + candidates[:shift]


def trials(run, artifacts, count, env):
    """A warm-up and `count` measured rounds. Every candidate once in each round, and another one first each time."""
    target = next(iter(artifacts.values()))["platform"]
    folder = run.folder / "trials"
    folder.mkdir(exist_ok=True)
    for number in range(count + 1):
        for candidate in rotated(sorted(artifacts), number):
            title = f"{'warm-up' if number == 0 else f'trial {number}'} of {candidate}"
            with apps.installed(run, artifacts[candidate]) as package:
                if package is None:
                    continue
                out = folder / f"{number}-{candidate}.json"
                command = [*apps.python(target), apps.HERE / "drive.py", "trial", target, candidate, package, out, LAUNCHES, IDLE]
                if not run.step(title, command, env=env, timeout=900) and not out.exists():
                    out.write_text(json.dumps({"candidate": candidate, "result": "fail", "why": "ended without an answer"}))


def measure(run, artifacts, count):
    if busy := doctor_module.Doctor().need_port():
        return run.record("trials", BLOCKED, busy)
    target = next(iter(artifacts.values()))["platform"]
    env = targets.environment()
    if target != "android":
        if target == "macos":
            env["FIELDROOM_MACOS"] = str(doctor_module.compiled())
        return trials(run, artifacts, count, env)
    try:
        with Emulator(run.folder / "emulator-trials.log") as emulator:
            return trials(run, artifacts, count, emulator.env)
    except NoEmulator as error:
        return run.record("trials", BLOCKED, str(error))


def working_copy(folder):
    """The files that git knows or would take, as they are now, in a repository of its own."""
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    for name in filter(None, names):
        if (ROOT / name).is_file():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, folder / name)


def build_times(run, target, candidates):
    """The experiment's build_times.py, which edits sources and deletes outputs. So it gets a copy to do that in."""
    copy = LOCAL / "copies" / run.folder.name
    out = run.folder / "builds"
    out.mkdir()
    try:
        working_copy(copy)
        env = targets.environment()
        env.pop("CARGO_TARGET_DIR", None)
        for candidate in candidates:
            run.step(f"build times of {candidate}", ["python3", copy / "experiments/renderers/tests/build_times.py",
                                                     target, out / f"{candidate}.json", candidate],
                     cwd=copy, env=env, timeout=4 * 3600)
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def power():
    if targets.HOST != "macos":
        return None
    source = doctor_module.ask("pmset", "-g", "batt") or ""
    settings = doctor_module.ask("pmset", "-g") or ""
    low = next((line.split()[-1] == "1" for line in settings.splitlines() if "lowpowermode" in line), None)
    return {"on_mains": "AC Power" in source, "low_power_mode": low}


def hardware():
    if targets.HOST == "macos":
        said = (doctor_module.ask("sysctl", "-n", "machdep.cpu.brand_string", "hw.memsize") or "unknown\n0").splitlines()
        return {"processor": said[0], "memory_gb": round(int(said[1]) / 1024**3)}
    info = Path("/proc/cpuinfo").read_text()
    name = next((line.split(":", 1)[1].strip() for line in info.splitlines() if line.startswith("model name")), "unknown")
    return {"processor": name, "memory_gb": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3)}


def versions(candidates):
    asked = {
        "system": ["sw_vers", "-productVersion"] if targets.HOST == "macos" else ["uname", "-r"],
        "rust": ["cargo", "--version"], "nsh": ["nsh", "--version"], 
        "flutter": ["flutter", "--version"] if set(candidates) & set(targets.ARCHIVED) else None,
        "xcode": ["xcodebuild", "-version"] if targets.HOST == "macos" else None}
    return {name: (doctor_module.ask(*command) or "missing").splitlines()[0] for name, command in asked.items() if command}


def spread(samples, digits):
    if not samples:
        return None
    return {"median": round(statistics.median(samples), digits), "min": round(min(samples), digits),
            "max": round(max(samples), digits), "n": len(samples)}


# title, unit, digits, and what a trial gives for it
METRICS = [
    ("Launch to a restored form", "ms", 0, lambda raw: raw["launch_ms"]),
    ("Resume from the home screen", "ms", 0, lambda raw: [raw["resume_ms"]]),
    ("Edit to shown", "ms", 2, lambda raw: [statistics.median(raw["saves"]["shown_us"]) / 1000]),
    ("Edit to stored", "ms", 2, lambda raw: [statistics.median(raw["saves"]["stored_us"]) / 1000]),
    ("Memory, idle", "MB", 1, lambda raw: [raw["memory_idle"] / MB]),
    ("Memory, peak", "MB", 1, lambda raw: [raw["memory_peak"] / MB]),
    ("Processor, idle", "% of one core", 2, lambda raw: [raw["idle_cpu_percent"]]),
]
BUILDS = [("Clean build, downloads kept", "clean"), ("Build after a label changed", "a label changed"),
          ("Build after the core changed", "the core changed")]


def collect(folder, candidates):
    """Numbers from this run's own files. A trial that failed is counted, and gives none."""
    rows, failures = [], []
    raws = {candidate: [] for candidate in candidates}
    for file in sorted((folder / "trials").glob("*.json"), key=lambda path: int(path.name.split("-")[0])):
        raw = json.loads(file.read_text())
        warm_up = file.name.startswith("0-")
        if raw["result"] != "pass":
            failures.append(f"{file.stem}: {raw.get('why')}")
        elif not warm_up:
            raws[raw["candidate"]].append(raw)
    for title, unit, digits, read in METRICS:
        values = {}
        for candidate in candidates:
            samples = [value for raw in raws[candidate] for value in read(raw) if value is not None]
            values[candidate] = spread(samples, digits)
        rows.append({"metric": title, "unit": unit, "values": values})
    for title, key in BUILDS:
        values = {}
        for candidate in candidates:
            file = folder / "builds" / f"{candidate}.json"
            seconds = json.loads(file.read_text())["seconds"].get(candidate, {}) if file.exists() else {}
            values[candidate] = spread(seconds.get(key), 1)
        rows.append({"metric": title, "unit": "s", "values": values})
    return rows, failures


def samples(folder):
    """Every trial and build time as it was written, the warm-up and the failures too."""
    return {kind: {file.stem: json.loads(file.read_text()) for file in sorted((folder / kind).glob("*.json"))} for kind in ("trials", "builds")}


def cell(value):
    if not value:
        return "–"
    return f"{value['median']:g} ({value['min']:g} to {value['max']:g}, n={value['n']})"


def scenarios(folder, target, candidates):
    found = {}
    for candidate in candidates:
        found[candidate] = {}
        for file in (folder / "results").glob(f"{target}-{candidate}*/{target}-{candidate}.json"):
            found[candidate] |= {name: entry["result"] for name, entry in json.loads(file.read_text())["scenarios"].items()}
    return found


def report(run, target, artifacts, candidates, facts):
    """<command>.json and <command>.md. Written also when something failed or is missing."""
    alone = len(candidates) == 1
    file = "benchmark" if alone else "compare"
    rows, failures = collect(run.folder, candidates)
    seen = scenarios(run.folder, target, candidates)
    names = [name for name in apps.scenario_names() if any(name in seen[candidate] for candidate in candidates)]
    unequal = [name for name in names if len({seen[candidate].get(name) for candidate in candidates}) > 1]
    broken = [name for name in names if any(seen[candidate].get(name) in (None, "fail") for candidate in candidates)]
    whole = {"revision": run.revision, "command": run.command, "started": run.started.isoformat(), "platform": target, **facts,
             "artifacts": {candidate: {key: value for key, value in made.items() if key != "path"} for candidate, made in artifacts.items()},
             "scenarios": seen, "metrics": rows, "failed_trials": failures, "samples": samples(run.folder)}
    (run.folder / f"{file}.json").write_text(json.dumps(whole, indent=1, ensure_ascii=False) + "\n")

    def table(title, read):
        return f"| {title} | " + " | ".join(read(candidate) for candidate in candidates) + " |"

    machine = facts["hardware"]
    head = "| | " + " | ".join(targets.NAMES[candidate] for candidate in candidates) + " |\n|---|" + "---|" * len(candidates)
    lines = [
        f"# {f'{targets.NAMES[candidates[0]]}, by itself' if alone else 'The clients'} on {target}", "",
        f"Revision `{run.revision['commit'][:12]}`{', with uncommitted changes' if run.revision['dirty'] else ''}. "
        f"{run.started:%Y-%m-%d %H:%M} UTC. {machine['processor']}, {machine['memory_gb']} GB, {targets.HOST} "
        f"{facts['versions']['system']}{'. An emulator, not a phone' if target == 'android' else ''}.",
        f"`{run.command}`", "",
        "## Scenarios" if alone else "## Do they do the same?", "", head,
        *(table(name, lambda one, name=name: seen[one].get(name, "not run")) for name in names), "",
    ]
    if not names:
        lines += ["No scenario was run." if alone else "No scenario was run, so nothing below ranks them.", ""]
    elif alone:
        lines += [f"**Failed or missing:** {', '.join(broken)}." if broken else "Nothing that was run failed.", "",
                  "One client was measured. This says nothing about another one, also not beside the numbers of the closed study, which are "
                  "from other machines.", ""]
    elif broken or unequal:
        lines += [f"**Not equal** in {', '.join(sorted(set(broken + unequal)))}. The numbers below don't rank them until that's explained.", ""]
    else:
        lines += ["Yes, in every scenario that was run.", ""]
    lines += ["## Measured", "", "Median (range, samples).", "", head]
    lines += [table(f"{row['metric']}, {row['unit']}", lambda one, row=row: cell(row["values"][one])) for row in rows]
    lines += [
        table("Main executable, MB", lambda one: f"{artifacts[one]['executable_bytes'] / MB:.2f}" if one in artifacts and artifacts[one]["executable_bytes"] else "–"),
        table("The app, MB" if target != "android" else "The package, MB", lambda one: f"{artifacts[one]['installed_bytes'] / MB:.1f}" if one in artifacts else "–"),
        table("Built for", lambda one: " and ".join(artifacts[one]["architectures"]) if one in artifacts else "–"), "",
        "## How", "",
        f"- One warm-up and {facts['trials']} trials{'' if alone else ' for each, one at a time, with another candidate first in each round'}. "
        f"Each trial starts from a fresh install and launches {LAUNCHES} times. The warm-up is kept in `trials/0-*` and not counted.",
        "- A launch is from the call that starts a new process to the frame with the restored form, which the app reports to the "
        "tests' server. The files are in the system's cache by then, so this is no cold start.",
        "- Edit to shown and to stored are measured inside the app, over 100 edits. Each sample is the median of one trial. "
        "The way from the key to the app isn't in it.",
        *sorted({f"- Idle memory is {raw['memory_metric']}. Peak memory is another count, {raw['peak_metric']}, after 100 saves and "
                 "100 times opening and closing. Don't subtract one from the other."
                 for file in (run.folder / "trials").glob("*.json") if "memory_metric" in (raw := json.loads(file.read_text()))}),
        f"- Idle processor time is over {IDLE} s, with the form open and an accessibility client connected. "
        "Linux and Android count in steps of 10 ms, so 0 means less than 0.1 %.",
        *([] if alone else ["- Flutter's main executable only starts the app. Its code and engine are in libraries beside it, so compare the whole app."]),
        "- Builds are of a copy of this checkout, by the experiment's `build_times.py`. The downloads of Cargo, Pub and Gradle are kept, and "
        "a clean build starts without outputs of its own.", "",
        "## Limits", "",
    ]
    limits = list(failures and [f"{len(failures)} trials failed and give no numbers: {'; '.join(failures)}"])
    for row in rows:
        if not any(row["values"].values()):
            why = {"Resume from the home screen": "only Android reports it. No common sign of it on a desktop"}.get(
                row["metric"], "nothing was measured in this run, see the summary")
            limits.append(f"{row['metric']}: not available, {why}")
    if len({tuple(made["architectures"]) for made in artifacts.values()}) > 1:
        limits.append("The packages aren't built for the same processors, so sizes and build times can't be compared")
    for when, state in (facts["power"] or {}).items():
        if state and (not state["on_mains"] or state["low_power_mode"]):
            limits.append(f"At the {when} the Mac was {'in low power mode' if state['on_mains'] else 'on its battery'}")
    limits += run.notes
    lines += [*(f"- {limit}" for limit in limits)] or ["- None that the run noticed"]
    lines += ["", f"Every sample is in `trials/` and `builds/`, together in `{file}.json`. The steps are in `summary.md`."]
    (run.folder / f"{file}.md").write_text("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines) + "\n")


def compare(run, doctor, target, candidates, count, builds, names):
    began = {"start": power()}
    if targets.HOST == "macos":
        import subprocess
        awake = subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])  # Ends with this process.
    artifacts = {}
    try:
        for candidate in candidates:
            if made := targets.build(run, doctor, candidate, target):
                artifacts[candidate] = made
        for made in artifacts.values():
            apps.test(run, doctor, made, names)
        ready = {one: made for one, made in artifacts.items() if not doctor.missing(target, one, installed=True)}
        if ready:
            measure(run, ready, count)
        else:
            run.record("trials", BLOCKED, "no app that can be used here")
        if builds:
            build_times(run, target, [one for one in candidates if one in artifacts])
        else:
            run.record("build times", "untested", "left out with BUILDS=0")
    finally:
        if targets.HOST == "macos":
            awake.terminate()
        facts = {"architecture": targets.ARCH, "hardware": hardware(), "versions": versions(candidates), "trials": count,
                 "power": began | {"end": power()} if began["start"] else None,
                 "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        report(run, target, artifacts, candidates, facts)
