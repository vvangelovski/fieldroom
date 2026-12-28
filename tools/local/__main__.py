#!/usr/bin/env python3
"""
The local workflow of docs/local-verification.md. `make` calls it, and it works without make.

    python3 tools/local <plan|fast|verify-changed|documents|doctor|tools|check|build-all|test-installed|verify|benchmark|compare>
"""

import argparse
import json
import sys

import apps
import checks
import compare
import plan
import targets
from doctor import Doctor
from steps import BLOCKED, FAIL, LOCAL, PASS, ROOT, UNSUPPORTED, UNTESTED, Run


COMMANDS = ("plan", "fast", "verify-changed", "documents", "doctor", "tools", "check", "build-all", "test-installed", "verify", "benchmark", "compare")
PLANNED = ("plan", "fast", "verify-changed")  # They follow the plan, and nothing else.
DEFAULTS = {"compare": targets.COMPARED, "benchmark": ("a",)}  # The others take what's maintained.


def parse(arguments):
    parser = argparse.ArgumentParser(prog="python3 tools/local", description="Build, test and measure Fieldroom on this machine.")
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("--platform", default="", help="linux, macos or android. Several with spaces. By default this machine's")
    parser.add_argument("--candidate", default="", help="example or a. Several with spaces")
    parser.add_argument("--scenarios", default="", help="only these of the experiment's scenarios, as R02 R08")
    parser.add_argument("--base", default="origin/main", help="plan, fast, verify: what this branch is compared with to see what changed")
    parser.add_argument("--full", action="store_true", help="plan, fast, verify: as if everything had changed")
    parser.add_argument("--json", action="store_true", help="plan: for a program")
    parser.add_argument("--scope", default="", help="doctor: only what these lanes of the plan need, as core or scenarios/macos, or `changed`")
    parser.add_argument("--trials", type=int, default=5, help="benchmark, compare: measured trials for each candidate")
    parser.add_argument("--builds", type=int, default=1, help="benchmark, compare: 0 leaves the build times out")
    parser.add_argument("--archived", action="store_true", help="also allow b and c, the Flutter clients of the closed study")
    options = parser.parse_args(arguments)
    if options.command in PLANNED and (options.platform or options.candidate or options.scenarios):
        parser.error(f"{options.command} follows the plan. `make verify` takes PLATFORM and CANDIDATE")
    if options.scope and options.command != "doctor":
        parser.error("only doctor takes a scope")
    if options.scope != "changed" and (wrong := set(options.scope.split()) - set(plan.LANES)):
        parser.error(f"no lane {' '.join(sorted(wrong))}, only `changed` or {' '.join(plan.LANES)}")
    options.platforms = options.platform.split() or [targets.HOST]
    options.candidates = options.candidate.split() or list(DEFAULTS.get(options.command, targets.MAINTAINED))
    if wrong := set(options.candidates) - set(targets.INPUTS):
        parser.error(f"no candidate {' '.join(sorted(wrong))}, only {' '.join(targets.INPUTS)}")
    if wrong := set(options.platforms) - set(targets.PLATFORMS):
        parser.error(f"no platform {' '.join(sorted(wrong))}, only {' '.join(targets.PLATFORMS)}")
    if not options.archived and (retired := [one for one in options.candidates if one in targets.ARCHIVED or options.command == "compare"]):
        what = "the comparison is" if options.command == "compare" else f"{' and '.join(targets.NAMES[one] for one in retired)}: archived, and"
        parser.error(f"{what} not a part of the daily work, so nothing was run. {targets.ARCHIVE}/README.md says how to run it again. "
                     "The maintained client is a, and `make benchmark` measures it")
    if options.command == "compare" and ("example" in options.candidates or len(set(options.candidates)) < 2):
        parser.error("compare takes at least two of a, b and c. `make benchmark` measures a alone")
    if options.command == "benchmark" and options.candidates != ["a"]:
        parser.error("benchmark takes a, the only client that reports measurements")
    if options.command in ("benchmark", "compare") and len(options.platforms) != 1:
        parser.error(f"{options.command} takes one platform at a time")
    if options.trials < 1:
        parser.error(f"{options.command} needs a trial")
    options.names = options.scenarios.split() or None
    if wrong := set(options.names or []) - set(apps.scenario_names()):
        parser.error(f"no scenario {' '.join(sorted(wrong))}, only {' '.join(apps.scenario_names())}")
    return options


def fresh(run, doctor, candidate, target):
    """What was built from these very sources, or a new build."""
    if made := targets.current(candidate, target):
        run.record(f"build {candidate} for {target}", PASS, f"already built from these sources, {made['digest'][:12]}")
        return made
    return targets.build(run, doctor, candidate, target)


def lane_app(lane):
    """The app and the platform of a lane that builds and uses one, or None."""
    group, _, job = lane.rpartition("/")
    return {"": ("example", job), "scenarios": ("a", job)}.get(group) if job in targets.PLATFORMS else None


def show(run, chosen):
    print("\n".join(chosen.lines()), flush=True)
    (run.folder / "plan.json").write_text(json.dumps(chosen.data(), indent=1) + "\n")


def fast(run, doctor, options):
    """The cheapest checks of what changed. No app is built or used, and it says what that leaves."""
    chosen = plan.local(options.base, full=options.full)
    show(run, chosen)
    left = [lane for lane in chosen.lanes if lane not in ("core", "django", "scenarios/cores")]
    checks.documents(run, tools=bool(chosen.full) or any(plan.route(file)[0] == tuple(plan.LANES) or file.startswith("tools/") for file in chosen.files))
    if "core" in chosen.lanes:
        checks.core(run, doctor, fast=True)
    if "django" in chosen.lanes:
        checks.django(run, doctor, fast=True)
    if "scenarios/cores" in chosen.lanes:
        checks.experiment(run, doctor, {"a"})
    if chosen.apps:
        if gone := [problem for need in checks.BRIDGE if (problem := getattr(doctor, f"need_{need}")())]:
            run.not_here("the types of the screens", "; ".join(gone), "`make verify-changed`")
        else:
            checks.bridge(run, doctor, chosen.apps, fast=True)
    for lane, what in {"core": "the oldest Rust", "django": "the newest Django, and PostgreSQL"}.items():
        if lane in chosen.lanes:
            run.not_here(what, "too slow for `fast`", f"`make verify-changed`, or {targets.lane_job(lane)}")
    for lane in left:
        run.not_here(plan.LANES[lane], "too slow for `fast`", f"`make verify-changed`, or {targets.lane_job(lane)}")


def verify_changed(run, doctor, options):
    """All of the plan. What this machine can't do is said, and then it isn't a pass."""
    chosen = plan.local(options.base, full=options.full)
    show(run, chosen)
    checks.documents(run)
    if "core" in chosen.lanes:
        checks.core(run, doctor)
    if "django" in chosen.lanes:
        checks.django(run, doctor, postgresql=True)
    if "scenarios/cores" in chosen.lanes:
        checks.experiment(run, doctor, {"a"})
    if "gates/session" in chosen.lanes:
        checks.session(run, doctor)
    if chosen.apps:
        checks.bridge(run, doctor, chosen.apps)
    for lane in chosen.lanes:
        what, job = plan.LANES[lane], targets.lane_job(lane)
        if lane in ("gates/macos", "gates/android"):
            run.record(what, UNTESTED, f"it has no command here, experiments/platform/README.md says how by hand. {job}")
        elif app := lane_app(lane):
            candidate, target = app
            if why := targets.unsupported(target):
                run.record(what, UNSUPPORTED, f"{why}. {job}")
            elif gone := doctor.missing(target, candidate, installed=True):
                run.record(what, BLOCKED, f"{'; '.join(gone)}. {job}")
            elif made := fresh(run, doctor, candidate, target):
                apps.test(run, doctor, made)


def verify(run, doctor, options):
    if options.candidate:
        reached = options.candidates
    else:
        chosen = plan.local(options.base, full=options.full)
        reached = chosen.apps
        show(run, chosen)
        if "django" in chosen.lanes:
            checks.django(run, doctor)
        if set(plan.GATES) & set(chosen.lanes):
            run.not_here("the two platform proofs", "experiments/platform/README.md has their commands", "CI jobs `gates / …`")
        if not reached:
            checks.documents(run)
            if "core" in chosen.lanes:
                checks.core(run, doctor)
            if "scenarios/cores" in chosen.lanes:
                checks.experiment(run, doctor, {"a"})
            return None
    checks.check(run, doctor, reached)
    # What wasn't asked for by name is tested where it can be, and otherwise said to be missing.
    platforms = options.platform.split() or targets.PLATFORMS
    for target in platforms:
        for candidate in reached:
            asked = bool(options.platform) or target == targets.HOST
            why = targets.unsupported(target) or "; ".join(doctor.missing(target, candidate, installed=True))
            if why and not asked:
                run.not_here(f"{candidate} on {target}", why, targets.job(candidate, target))
            elif made := fresh(run, doctor, candidate, target):
                apps.test(run, doctor, made, options.names)
    if "example" in reached and "android" in platforms and targets.ARCH == "arm64":
        run.not_here("the example's x86-64 package for Android", "this machine's emulator is arm64", "CI job `android`")
    return None


def main(arguments):
    options = parse(arguments)
    if options.command == "plan":
        chosen = plan.local(options.base, full=options.full)
        print(json.dumps(chosen.data(), indent=1) if options.json else "\n".join(chosen.lines()))
        return 0
    run, doctor = Run(options.command, arguments[1:]), Doctor()
    try:
        if options.scope:
            lanes = plan.local(options.base).lanes if options.scope == "changed" else options.scope.split()
            doctor.report_lanes(run, {lane: lane_app(lane) for lane in lanes})
        elif options.command == "doctor":
            doctor.report(run, options.platform.split() or targets.PLATFORMS, options.candidates, options.platforms)
        elif options.command == "tools":
            run.step("nsh", [ROOT / "scripts/install-nsh.sh", ROOT / ".nsh-dist"])
            if set(options.candidates) & set(targets.ARCHIVED):
                if doctor.need_flutter():
                    run.step("Flutter", [targets.EXPERIMENT / "install-flutter.sh", LOCAL])
                else:
                    run.record("Flutter", PASS, "it's there already")
        elif options.command == "check":
            if not options.candidate:
                checks.django(run, doctor)
            checks.check(run, doctor, options.candidates)
        elif options.command == "documents":
            checks.documents(run)
        elif options.command == "fast":
            fast(run, doctor, options)
        elif options.command == "verify-changed":
            verify_changed(run, doctor, options)
        elif options.command == "verify":
            verify(run, doctor, options)
        elif options.command in ("benchmark", "compare"):
            compare.compare(run, doctor, options.platforms[0], options.candidates, options.trials, options.builds, options.names)
        else:
            for target in options.platforms:
                for candidate in options.candidates:
                    if options.command == "build-all":
                        targets.build(run, doctor, candidate, target)
                    elif made := fresh(run, doctor, candidate, target):
                        apps.test(run, doctor, made, options.names)
    except KeyboardInterrupt:
        run.record(options.command, FAIL, "interrupted")
    except Exception as error:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        run.record(options.command, FAIL, f"{type(error).__name__}: {error}")
    return run.finish()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
