#!/usr/bin/env python3
"""
The local workflow of docs/local-verification.md. `make` calls it, and it works without make.

    python3 tools/local <doctor|tools|check|build-all|test-installed|verify|compare> [--platform macos] [--candidate "a b"]
"""

import argparse
import sys

import apps
import checks
import compare
import targets
from doctor import Doctor
from steps import FAIL, LOCAL, PASS, ROOT, Run


def parse(arguments):
    parser = argparse.ArgumentParser(prog="python3 tools/local", description="Build, test and compare Fieldroom on this machine.")
    parser.add_argument("command", choices=["doctor", "tools", "check", "build-all", "test-installed", "verify", "compare"])
    parser.add_argument("--platform", default="", help="linux, macos or android. Several with spaces. By default this machine's")
    parser.add_argument("--candidate", default="", help="example, a, b or c. Several with spaces")
    parser.add_argument("--scenarios", default="", help="only these of the experiment's scenarios, as R02 R08")
    parser.add_argument("--base", default="origin/main", help="verify: what this branch is compared with to see what changed")
    parser.add_argument("--trials", type=int, default=5, help="compare: measured trials for each candidate")
    parser.add_argument("--builds", type=int, default=1, help="compare: 0 leaves the build times out")
    options = parser.parse_args(arguments)
    options.platforms = options.platform.split() or [targets.HOST]
    options.candidates = options.candidate.split() or list(targets.COMPARED if options.command == "compare" else targets.INPUTS)
    if wrong := set(options.candidates) - set(targets.INPUTS):
        parser.error(f"no candidate {' '.join(sorted(wrong))}, only {' '.join(targets.INPUTS)}")
    if wrong := set(options.platforms) - set(targets.PLATFORMS):
        parser.error(f"no platform {' '.join(sorted(wrong))}, only {' '.join(targets.PLATFORMS)}")
    if options.command == "compare" and ("example" in options.candidates or len(options.platforms) != 1):
        parser.error("compare takes a, b and c, on one platform at a time")
    if options.trials < 1:
        parser.error("compare needs a trial")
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


def verify(run, doctor, options):
    if options.candidate:
        reached = options.candidates
    else:
        files = checks.changed(options.base)
        reached = checks.reached(files)
        print(f"{len(files)} files differ from {options.base}. They reach: {', '.join(reached) or 'no app'}")
        if checks.reaches_django(files):
            checks.django(run, doctor)
    if not reached:
        return checks.documents(run)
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
    run, doctor = Run(options.command, arguments[1:]), Doctor()
    try:
        if options.command == "doctor":
            doctor.report(run, options.platform.split() or targets.PLATFORMS, options.candidates, options.platforms)
        elif options.command == "tools":
            run.step("nsh", [ROOT / "scripts/install-nsh.sh", ROOT / ".nsh-dist"])
            if set(options.candidates) & {"b", "c"}:
                if doctor.need_flutter():
                    run.step("Flutter", [targets.EXPERIMENT / "install-flutter.sh", LOCAL])
                else:
                    run.record("Flutter", PASS, "it's there already")
        elif options.command == "check":
            if not options.candidate:
                checks.django(run, doctor)
            checks.check(run, doctor, options.candidates)
        elif options.command == "verify":
            verify(run, doctor, options)
        elif options.command == "compare":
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
