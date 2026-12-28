"""The local workflow's own promises: it says what failed, what's missing and what wasn't run, and it cleans up."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import apps
import checks
import compare
import doctor
import drive
import targets
from doctor import Doctor
from steps import ROOT, Run

HERE = Path(__file__).resolve().parent


class Case(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve() / "checkout"
        self.root.mkdir()
        self.write("file.txt", "one")
        self.write(".gitignore", ".local/\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "first")
        self.said = io.StringIO()
        redirect = contextlib.redirect_stdout(self.said)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def git(self, *command):
        subprocess.run(["git", *command], cwd=self.root, check=True, capture_output=True)

    def write(self, name, text):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text)

    def run_here(self, command="check"):
        return Run(command, [], runs=self.root / ".local/runs", root=self.root)

    def ended(self, run):
        code = run.finish()
        return code, json.loads((run.folder / "summary.json").read_text())


class Steps(Case):
    def test_all_passed(self):
        run = self.run_here()
        self.assertTrue(run.step("fine", ["true"]))
        self.assertEqual(self.ended(run)[0], 0)

    def test_a_failing_command_fails_the_run_and_the_rest_is_still_told(self):
        run = self.run_here()
        self.assertFalse(run.step("broken", ["sh", "-c", "echo the reason; exit 3"]))
        run.step("fine", ["true"])
        code, summary = self.ended(run)
        self.assertEqual((code, summary["result"]), (1, "failed"))
        self.assertEqual([step["status"] for step in summary["steps"]], ["fail", "pass"])
        self.assertIn("the reason", self.said.getvalue())

    def test_a_missing_program_is_blocked_and_not_passed(self):
        run = self.run_here()
        run.step("fine", ["true"])
        run.step("tool", ["no-such-tool-here"])
        code, summary = self.ended(run)
        self.assertEqual((code, summary["result"], summary["steps"][1]["status"]), (2, "incomplete", "blocked"))

    def test_nothing_run_is_not_passed(self):
        self.assertEqual(self.ended(self.run_here())[0], 2)

    def test_too_long_ends_the_command_and_its_children(self):
        run = self.run_here()
        mark = self.root / ".local/child"
        run.step("slow", ["sh", "-c", f"sleep 60 & echo $! > {mark}; wait"], timeout=1)
        self.assertEqual(self.ended(run)[0], 1)
        time.sleep(0.1)
        state = subprocess.run(["ps", "-o", "stat=", "-p", mark.read_text().strip()], capture_output=True, text=True, check=False).stdout
        self.assertIn(state.strip()[:1], ("", "Z"))

    def test_a_changed_working_tree_is_told(self):
        run = self.run_here()
        run.step("rude", ["sh", "-c", "echo two > file.txt"])
        self.assertEqual(self.ended(run)[0], 1)

    def test_two_runs_at_once_have_a_folder_each(self):
        self.assertNotEqual(self.run_here().folder, self.run_here().folder)


class TheCommand(unittest.TestCase):
    """The real command and the real Makefile, with a machine that has no tools."""

    def make(self, *arguments):
        """What `make` says there, and which of the archived clients' tools it started. Those only leave a note."""
        with tempfile.TemporaryDirectory() as folder:
            for name in ("python3", "git", "uname"):
                found = sys.executable if name == "python3" else subprocess.check_output(["which", name], text=True).strip()
                os.symlink(found, f"{folder}/{name}")
            for name in ("flutter", "dart"):
                Path(folder, name).write_text(f"#!/bin/sh\necho {name} >> '{folder}/started'\nexit 1\n")
                Path(folder, name).chmod(0o755)
            environment = {"PATH": folder, "HOME": folder}
            make = subprocess.check_output(["which", "make"], text=True).strip()
            done = subprocess.run([make, *arguments, "SHELL=/bin/sh"], cwd=ROOT, env=environment, capture_output=True, text=True, check=False)
            started = Path(folder, "started")
            return done, started.read_text().split() if started.exists() else []

    def test_make_passes_a_missing_tool_on(self):
        done, _started = self.make("build-all", "CANDIDATE=a", "PLATFORM=android")
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("INCOMPLETE (1 blocked)", done.stdout)
        self.assertIn("Android SDK is missing", done.stdout)

    def test_the_daily_commands_never_start_flutter_or_dart(self):
        for command in ("doctor", "build-all", "test-installed"):
            done, started = self.make(command, "PLATFORM=android")
            self.assertEqual(started, [], command)
            self.assertNotIn("lutter", done.stdout + done.stderr, command)
            self.assertIn("a for android" if command == "doctor" else "build a for android", done.stdout)

    def test_flutter_is_asked_when_an_archived_client_is_wanted(self):
        done, started = self.make("doctor", "PLATFORM=android", "CANDIDATE=c", "ARCHIVED=1")
        self.assertIn("flutter", started)
        self.assertIn("c for android", done.stdout)

    def test_an_archived_client_is_refused_and_nothing_else_runs_instead(self):
        for arguments in (["test-installed", "CANDIDATE=b"], ["check", "CANDIDATE=a c"], ["tools", "CANDIDATE=c"], ["compare"],
                          ["compare", "CANDIDATE=a"], ["compare", "ARCHIVED=1", "CANDIDATE=a"], ["benchmark", "ARCHIVED=1", "CANDIDATE=b"]):
            done, started = self.make(*arguments)
            self.assertNotEqual(done.returncode, 0, arguments)
            self.assertEqual((done.stdout, started), ("", []), arguments)
            self.assertIn("benchmark", done.stderr, arguments)

    def test_what_each_command_takes_by_itself(self):
        import runpy
        parse = runpy.run_path(str(HERE / "__main__.py"))["parse"]
        for command in ("doctor", "tools", "check", "build-all", "test-installed", "verify"):
            self.assertEqual(parse([command]).candidates, ["example", "a"], command)
        self.assertEqual(parse(["benchmark"]).candidates, ["a"])
        self.assertEqual(parse(["compare", "--archived"]).candidates, ["a", "b", "c"])

    def test_a_platform_of_another_system_is_unsupported(self):
        other = "macos" if targets.HOST == "linux" else "linux"
        done = subprocess.run([sys.executable, HERE, "build-all", "--platform", other, "--candidate", "a"], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("UNSUPPORTED", done.stdout)


class Artifacts(Case):
    def setUp(self):
        super().setUp()
        for name, value in {"ROOT": self.root, "LOCAL": self.root / ".local", "INPUTS": {"c": ["file.txt"]}}.items():
            patch = mock.patch.object(targets, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(targets.fingerprint, "__defaults__", (self.root,))
        patch.start()
        self.addCleanup(patch.stop)
        folder = targets.folder_of("c", "android")
        self.write(".local/artifacts/android-c/c.apk", "package")
        note = {"package": "c.apk", "sources": targets.fingerprint(["file.txt"]), "digest": targets.digest(folder / "c.apk")}
        (folder / "artifact.json").write_text(json.dumps(note))

    def test_what_was_built_from_these_sources_is_used(self):
        self.assertTrue(targets.current("c", "android"))

    def test_an_edit_makes_it_stale(self):
        self.write("file.txt", "two")
        self.assertIsNone(targets.current("c", "android"))

    def test_a_package_that_changed_is_not_used(self):
        self.write(".local/artifacts/android-c/c.apk", "other")
        self.assertIsNone(targets.current("c", "android"))

    def test_a_failed_build_leaves_nothing_to_use(self):
        doctor = mock.Mock(missing=mock.Mock(return_value=[]))
        run = self.run_here()
        with mock.patch.object(targets, "unsupported", return_value=None), \
                mock.patch.object(targets, "revision", return_value={"commit": "0" * 40, "dirty": False}), \
                mock.patch.object(targets, "EXPERIMENT", self.root / "nowhere"):
            self.assertIsNone(targets.build(run, doctor, "c", "android"))
        self.assertNotEqual(self.ended(run)[0], 0)


class InstalledApps(Case):
    made = {"platform": "linux", "candidate": "a", "build_id": "local-1"}

    def judged(self, wanted, found):
        run = self.run_here()
        results = self.root / ".local/results.json"
        results.write_text(json.dumps({"scenarios": found}))
        apps.judge(run, "use a", results, wanted, self.made)
        return *self.ended(run), run

    def test_untested_is_told_and_alone_it_is_no_pass(self):
        untested = {"result": "untested", "why": "no touch"}
        code, summary, _run = self.judged(["R01", "R10"], {"R01": {"result": "pass"}, "R10": untested})
        self.assertEqual((code, len(summary["not_covered_here"])), (0, 1))
        self.assertEqual(self.judged(["R10"], {"R10": untested})[0], 2)

    def test_a_scenario_without_a_result_fails(self):
        self.assertEqual(self.judged(["R01", "R02"], {"R01": {"result": "pass"}})[0], 1)

    def test_the_screen_has_to_show_this_build(self):
        for build, code in {"Build local-1": 0, "Build local-2": 1}.items():
            self.assertEqual(self.judged(["R08"], {"R08": {"result": "pass", "observed": {"build": build}}})[0], code)

    def test_a_persons_data_stays(self):
        ours = apps.Ours(self.root / "Library", self.root / ".local/app-data.json")
        self.write("Library/org.theirs/file", "work")
        self.assertIn("org.theirs", ours.claim("org.theirs"))
        ours.erase("org.theirs")
        self.assertTrue((self.root / "Library/org.theirs/file").exists())

    def test_our_data_goes_also_after_a_run_that_was_cut_off(self):
        ours = apps.Ours(self.root / "Library", self.root / ".local/app-data.json")
        self.assertIsNone(ours.claim("org.ours"))
        self.write("Library/org.ours/file", "draft")
        self.assertIsNone(ours.claim("org.ours"))
        self.assertFalse((self.root / "Library/org.ours").exists())
        ours.release("org.ours")
        self.write("Library/org.ours/file", "from somebody else")
        self.assertIsNotNone(ours.claim("org.ours"))

    def test_the_keyboard_is_taken_away_last(self):
        names = apps.scenario_names()
        self.assertEqual(names[-1], "R10")
        self.assertIn("offline", names)


class Checks(Case):
    def test_what_a_change_reaches(self):
        for files, wanted in {
            ("README.md", "docs/adr/README.md"): [],
            ("crates/fieldroom-core/src/drafts.rs",): ["example", "a"],
            ("experiments/renderers/dart_core/lib/src/drafts.dart", "experiments/renderers/flutter/ui/lib/src/app.dart"): [],
            ("experiments/renderers/archive/README.md", "experiments/renderers/install-flutter.sh"): [],
            ("experiments/renderers/tests/scenarios.py",): ["a"],
            ("examples/inspections/src/ui/index.tsx",): ["example", "a"],
            ("examples/inspections/App.tsx",): ["example"],
            ("experiments/renderers/nsh/App.tsx", "README.md"): ["a"],
            ("django-fieldroom/src/fieldroom/sites.py", "examples/inspections-server/manage.py"): [],
            ("something/new.py",): ["example", "a"],
        }.items():
            self.assertEqual(checks.reached(files), wanted, files)

    def test_what_reaches_the_django_package(self):
        for file, wanted in {
            "django-fieldroom/src/fieldroom/sites.py": True,
            "examples/inspections-server/jobs/models.py": True,
            "scripts/test-django.sh": True,
            "protocol/v1/errors.json": True,
            "django-fieldroom/README.md": False,
            "examples/inspections/App.tsx": False,
        }.items():
            self.assertEqual(checks.reaches_django([file]), wanted, file)

    def test_links_and_jobs(self):
        self.write("a.md", "[fine](file.txt#part) [gone](gone.md) [web](https://example.com)\n```\n[code](x)\n```\n")
        self.assertEqual(checks.broken_links(self.root), ["a.md: gone.md"])
        self.write(".github/workflows/ci.yml", "name: CI\njobs:\n  core:\n    runs-on: x\n  linux:\n    runs-on: x\n")
        self.write("guide.md", "| `ci.yml` | `core` | make check |\n")
        self.assertEqual(checks.unmapped_jobs(self.root, self.root / "guide.md"), ["ci.yml: linux"])


    def test_the_archive_is_whole_and_a_change_of_it_is_told(self):
        self.assertEqual(checks.changed_archive(), "")
        note = {"revision": "abc", "frozen": ["old"], "fingerprint": ""}
        self.write("old/app.dart", "as measured")
        note["fingerprint"] = targets.fingerprint(["old"], self.root)
        self.write(f"{targets.ARCHIVE}/archive.json", json.dumps(note))
        self.assertEqual(checks.changed_archive(self.root), "")
        self.write("old/app.dart", "edited")
        self.assertIn("changed since abc", checks.changed_archive(self.root))
        (self.root / "old/app.dart").unlink()
        (self.root / "old").rmdir()
        self.assertIn("gone: old", checks.changed_archive(self.root))


class Comparison(Case):
    def test_another_one_is_first_each_round(self):
        self.assertEqual([compare.rotated(["a", "b", "c"], n)[0] for n in range(4)], ["a", "b", "c", "a"])

    def raw(self, launch, result="pass"):
        return json.dumps({"candidate": "a", "result": result, "why": "it broke", "launch_ms": [launch], "resume_ms": None, "memory_idle": 1,
                           "memory_peak": 1, "idle_cpu_percent": 0, "saves": {"shown_us": [1], "stored_us": [1]}})

    def test_the_warm_up_and_failures_give_no_numbers(self):
        for name, text in {"0-a": self.raw(900), "1-a": self.raw(100), "2-a": self.raw(300), "3-a": self.raw(1, "fail")}.items():
            self.write(f".local/run/trials/{name}.json", text)
        rows, failures = compare.collect(self.root / ".local/run", ["a"])
        self.assertEqual(rows[0]["values"]["a"], {"median": 200, "min": 100, "max": 300, "n": 2})
        self.assertIsNone(rows[1]["values"]["a"])
        self.assertEqual(failures, ["3-a: it broke"])
        self.assertEqual(set(compare.samples(self.root / ".local/run")["trials"]), {"0-a", "1-a", "2-a", "3-a"})

    def test_processor_time_with_a_name_that_has_spaces(self):
        self.assertEqual(drive.cpu_from_stat("12 (a (b) c) S 1 2 3 4 5 6 7 8 9 10 30 12 0 0"), 420_000_000)


@unittest.skipUnless(targets.HOST == "macos", "macOS only")
class AskingMacOS(unittest.TestCase):
    def test_what_this_very_process_uses(self):
        made = doctor.compiled()
        self.assertIsNotNone(made, "macos.swift doesn't compile")
        said = json.loads(subprocess.check_output([made, "process", str(os.getpid())]))
        self.assertGreater(said["peak"], 1_000_000)
        self.assertGreaterEqual(said["peak"], said["memory"] // 2)
        # In nanoseconds: Python counts the same, and starting it took some of it.
        self.assertLess(abs(said["cpu_ns"] / 1e9 - time.process_time()), 0.5)

    def test_the_session_is_told(self):
        said = json.loads(subprocess.check_output([doctor.compiled(), "session"]))
        self.assertEqual(set(said), {"accessibility", "screen_recording", "screen", "keyboard"})


class Prerequisites(unittest.TestCase):
    def test_each_is_named_with_what_to_do(self):
        asked = Doctor()
        with mock.patch("doctor.ask", return_value=None), mock.patch("targets.android_sdk", return_value=None):
            for target in targets.PLATFORMS:
                for candidate in targets.INPUTS:
                    if target == "macos":
                        continue
                    missing = asked.missing(target, candidate, installed=True)
                    self.assertTrue(missing, (target, candidate))
                    self.assertTrue(all(isinstance(problem, str) for problem in missing))


if __name__ == "__main__":
    unittest.main()
